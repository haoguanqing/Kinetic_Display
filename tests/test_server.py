import argparse

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from kinetic.calibration import Calibration, PositionCalibration, save_calibration
from kinetic.engine import Engine
from kinetic.fakeserial import ErrorRegister, FakeSerial
from kinetic.hardware import HardwareOutput
from kinetic.motion import DEFAULT_CONFIG_PATH as MOTION_CONFIG_PATH
from kinetic.motion import Limiter
from kinetic.server import allowed_origins, build_outputs, create_app, main

ORIGIN = "http://127.0.0.1:8765"


def make_client(static_dir):
    app = create_app(origins=allowed_origins(8765), rate_hz=200.0, static_dir=static_dir)
    return TestClient(app)


@pytest.fixture
def client(tmp_path):
    with make_client(tmp_path / "missing") as c:
        yield c


def receive_until(ws, type_, check=lambda m: True, limit=200):
    for _ in range(limit):
        message = ws.receive_json()
        if message["type"] == type_ and check(message):
            return message
    raise AssertionError(f"no matching {type_} message in {limit} messages")


def test_client_gets_state_then_a_stream_of_frames(client):
    with client.websocket_connect("/ws", headers={"origin": ORIGIN}) as ws:
        state = ws.receive_json()
        assert (state["type"], state["rows"], state["cols"]) == ("state", 1, 8)
        frames = [receive_until(ws, "frame") for _ in range(3)]
        assert all(len(f["heights"]) == 8 for f in frames)
        assert frames[0]["seq"] < frames[1]["seq"] < frames[2]["seq"]


def test_control_message_updates_state_and_frames(client):
    with client.websocket_connect("/ws", headers={"origin": ORIGIN}) as ws:
        ws.send_json({"type": "set_grid", "v": 3, "rows": 3, "cols": 5})
        state = receive_until(ws, "state", lambda m: m["rows"] == 3)
        assert state["cols"] == 5
        frame = receive_until(ws, "frame", lambda m: m["rows"] == 3)
        assert (frame["cols"], len(frame["heights"])) == (5, 15)


def test_state_changes_reach_every_client(client):
    with client.websocket_connect("/ws", headers={"origin": ORIGIN}) as a:
        with client.websocket_connect("/ws", headers={"origin": ORIGIN}) as b:
            receive_until(b, "state")
            a.send_json({"type": "pause", "v": 3})
            assert receive_until(b, "state")["playing"] is False


@pytest.mark.parametrize(
    ("text", "want_request"),
    [('{"type": "dance", "v": 3}', "dance"), ("not json", None), ('{"type": "play", "v": 3', None)],
)
def test_invalid_message_gets_an_error(client, text, want_request):
    with client.websocket_connect("/ws", headers={"origin": ORIGIN}) as ws:
        ws.send_text(text)
        error = receive_until(ws, "error")
        assert error["request"] == want_request
        assert error["message"]


MALFORMED = {
    "type is a list": '{"type": [], "v": 3}',
    "type is an object": '{"type": {}, "v": 3}',
    "321-digit integer": (
        '{"type": "set_effect", "v": 3, "effect": "wave", "params": {"travel_speed": ' + "9" * 321 + "}}"
    ),
    "integer past Python's digit limit": (
        '{"type": "set_effect", "v": 3, "effect": "wave", "params": {"travel_speed": ' + "9" * 5000 + "}}"
    ),
    "nested past the decoder's depth limit": "[" * 100_000 + "]" * 100_000,
}


@pytest.mark.parametrize("text", MALFORMED.values(), ids=MALFORMED.keys())
def test_connection_survives_malformed_messages(client, text):
    with client.websocket_connect("/ws", headers={"origin": ORIGIN}) as ws:
        ws.send_text(text)
        assert receive_until(ws, "error")["message"]
        ws.send_json({"type": "pause", "v": 3})
        assert receive_until(ws, "state", lambda m: m["playing"] is False)


def test_binary_message_gets_an_error(client):
    with client.websocket_connect("/ws", headers={"origin": ORIGIN}) as ws:
        ws.send_bytes(b"\x00")
        assert receive_until(ws, "error")["request"] is None


def test_rejects_another_sites_page(client):
    with pytest.raises(WebSocketDisconnect) as excinfo:
        with client.websocket_connect("/ws", headers={"origin": "https://example.com"}) as ws:
            ws.receive_json()
    assert excinfo.value.code == 1008


@pytest.mark.parametrize("headers", [{"origin": "http://localhost:5173"}, {}])
def test_accepts_vite_dev_server_and_non_browser_clients(client, headers):
    with client.websocket_connect("/ws", headers=headers) as ws:
        assert ws.receive_json()["type"] == "state"


def test_serves_the_built_web_app(tmp_path):
    (tmp_path / "index.html").write_text("<p>simulator</p>", encoding="utf-8")
    with make_client(tmp_path) as c:
        response = c.get("/")
    assert response.status_code == 200
    assert "<p>simulator</p>" in response.text


def test_page_is_rechecked_on_every_load_so_a_rebuild_shows_up(tmp_path):
    (tmp_path / "index.html").write_text("<p>simulator</p>", encoding="utf-8")
    with make_client(tmp_path) as c:
        response = c.get("/")
    assert response.headers["cache-control"] == "no-cache"


def test_explains_how_to_build_when_the_web_app_is_missing(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "npm run build" in response.text


# --- motion limiter -------------------------------------------------------------------


def test_frames_are_limited(client):
    with client.websocket_connect("/ws", headers={"origin": ORIGIN}) as ws:
        ws.send_json({"type": "set_effect", "v": 3, "effect": "manual"})
        receive_until(ws, "state", lambda m: m["effect"] == "manual")
        for _ in range(60):  # let the wave settle into the held pose
            receive_until(ws, "frame")
        ws.send_json({"type": "set_pixels", "v": 3, "pixels": [{"row": 0, "col": 0, "height": 1.0}]})
        receive_until(ws, "state")
        # The jump to 1.0 is ramped, so frames in between show it on its way.
        receive_until(ws, "frame", lambda m: 0.0 < m["heights"][0] < 1.0 and m["heights"][0] != 0.5)


# --- hardware -------------------------------------------------------------------------

GET_ERRORS = b"\xa1"
OFF = bytes.fromhex("9f 08 00" + " 00 00" * 8)
CAL = Calibration(tuple(PositionCalibration(p, p, 1000.0, 2000.0, 0.0, 20.0) for p in range(8)))


class BreakableEngine(Engine):
    """An engine whose tick raises once `broken` is set, standing in for any bug in the loop."""

    broken = False

    def tick(self, dt):
        if self.broken:
            raise RuntimeError("engine bug")
        return super().tick(dt)


class Rig:
    def __init__(self, tmp_path, errors=0):
        self.engine = BreakableEngine()
        self.register = ErrorRegister(errors)
        self.port = FakeSerial(replies={GET_ERRORS: self.register})
        limiter = Limiter.from_mm(max_speed_mm_s=30, max_accel_mm_s2=300, travel_mm=20)
        self.hw = HardwareOutput(
            open_port=lambda: self.port,
            calibration=CAL,
            limiter=limiter,
            rest_height=0.0,
            arm_stagger_s=0.01,
            simulated=True,
            stall_fault_s=10.0,  # these tests run in real time; a slow CI runner mustn't count as a stall
        )
        app = create_app(
            origins=allowed_origins(8765),
            engine=self.engine,
            limiter=limiter,
            hardware=self.hw,
            rate_hz=100.0,
            static_dir=tmp_path,
        )
        self.client = TestClient(app)

    def connect(self):
        return self.client.websocket_connect("/ws", headers={"origin": ORIGIN})


def hw_state(name):
    return lambda m: m["hardware"]["state"] == name


def arm_and_run(ws):
    ws.send_json({"type": "hw_arm", "v": 3})
    receive_until(ws, "state", hw_state("armed"), limit=2000)
    ws.send_json({"type": "play", "v": 3})
    receive_until(ws, "state", hw_state("running"))


def test_state_reports_the_hardware(tmp_path):
    rig = Rig(tmp_path)
    with rig.client, rig.connect() as ws:
        hardware = ws.receive_json()["hardware"]
    assert hardware == {"available": True, "state": "disconnected", "error": None, "armed_channels": 0, "simulated": True}


def test_arm_play_stop_disconnect(tmp_path):
    rig = Rig(tmp_path)
    with rig.client, rig.connect() as ws:
        ws.send_json({"type": "hw_arm", "v": 3})
        arming = receive_until(ws, "state", hw_state("arming"))
        assert arming["hardware"]["armed_channels"] <= 1
        receive_until(ws, "state", lambda m: m["hardware"]["armed_channels"] == 4, limit=2000)
        receive_until(ws, "state", hw_state("armed"), limit=2000)
        ws.send_json({"type": "play", "v": 3})
        receive_until(ws, "state", hw_state("running"))
        ws.send_json({"type": "hw_stop", "v": 3})
        receive_until(ws, "state", hw_state("stopping"))
        receive_until(ws, "state", hw_state("stopped"), limit=2000)
        ws.send_json({"type": "hw_disconnect", "v": 3})
        receive_until(ws, "state", hw_state("disconnected"))
    writes = rig.port.writes
    assert writes[0] == GET_ERRORS
    assert writes[-1] == OFF
    assert all(w == GET_ERRORS or w[:3] == bytes.fromhex("9f 08 00") for w in writes)


def test_set_grid_refused_while_armed(tmp_path):
    rig = Rig(tmp_path)
    with rig.client, rig.connect() as ws:
        arm_and_run(ws)
        ws.send_json({"type": "set_grid", "v": 3, "rows": 8, "cols": 8})
        error = receive_until(ws, "error")
        assert error["request"] == "set_grid"
        frame = receive_until(ws, "frame")
        assert (frame["rows"], frame["cols"]) == (1, 8)


def test_arm_refused_on_another_grid(tmp_path):
    rig = Rig(tmp_path)
    with rig.client, rig.connect() as ws:
        ws.send_json({"type": "set_grid", "v": 3, "rows": 8, "cols": 8})
        receive_until(ws, "state", lambda m: m["rows"] == 8)
        ws.send_json({"type": "hw_arm", "v": 3})
        assert "1 × 8" in receive_until(ws, "error")["message"]
        for _ in range(20):
            receive_until(ws, "frame")
    assert rig.port.writes == []  # 8 x 8 frames never reach the hardware


def test_failed_arm_reports_why_to_everyone(tmp_path):
    rig = Rig(tmp_path, errors=0x0001)
    with rig.client, rig.connect() as a, rig.connect() as b:
        receive_until(b, "state")
        a.send_json({"type": "hw_arm", "v": 3})
        assert "0x0001" in receive_until(a, "error")["message"]
        state = receive_until(b, "state", lambda m: m["hardware"]["error"] is not None)
        assert state["hardware"]["state"] == "disconnected"


def test_controlling_browser_leaving_stops_the_hardware(tmp_path):
    rig = Rig(tmp_path)
    with rig.client, rig.connect() as watcher:
        with rig.connect() as controller:
            arm_and_run(controller)
        receive_until(watcher, "state", hw_state("stopped"), limit=3000)


def test_another_browser_leaving_changes_nothing(tmp_path):
    rig = Rig(tmp_path)
    with rig.client, rig.connect() as controller:
        arm_and_run(controller)
        with rig.connect() as other:
            other.receive_json()
        for _ in range(30):
            receive_until(controller, "frame")
        assert rig.hw.state == "running"


def test_shutdown_turns_everything_off(tmp_path):
    rig = Rig(tmp_path)
    with rig.client, rig.connect() as ws:
        arm_and_run(ws)
    assert rig.port.writes[-1] == OFF
    assert rig.hw.state == "disconnected"


def test_manual_mode_starts_from_the_heights_on_screen(tmp_path):
    rig = Rig(tmp_path)
    with rig.client, rig.connect() as ws:
        ws.send_json({"type": "hw_arm", "v": 3})
        receive_until(ws, "state", hw_state("armed"), limit=2000)  # the heads sit at the rest pose, 0
        ws.send_json({"type": "hw_disconnect", "v": 3})
        ws.send_json({"type": "set_effect", "v": 3, "effect": "manual"})
        receive_until(ws, "state", lambda m: m["effect"] == "manual")
        frames = [receive_until(ws, "frame")["heights"] for _ in range(30)]
    # Not the wave the engine was running underneath (0 to 1): the pose that was shown, held.
    assert all(max(h) < 0.1 for h in frames)


def test_loop_crash_switches_the_hardware_off(tmp_path):
    rig = Rig(tmp_path)
    with rig.client, rig.connect() as ws:
        arm_and_run(ws)
        rig.engine.broken = True
        assert "animation loop" in receive_until(ws, "error")["message"]
        state = receive_until(ws, "state", hw_state("off"))
        assert "animation loop" in state["hardware"]["error"]
        assert rig.port.writes[-1] == OFF
        with rig.connect() as late:  # a browser that connects afterwards is told too
            receive_until(late, "state")
            assert "animation loop" in receive_until(late, "error")["message"]
    assert rig.hw.state == "disconnected"  # shutdown still cleans up after a failed loop


def test_loop_crash_without_hardware_is_reported(tmp_path):
    engine = BreakableEngine()
    app = create_app(origins=allowed_origins(8765), engine=engine, rate_hz=100.0, static_dir=tmp_path)
    with TestClient(app) as c, c.websocket_connect("/ws", headers={"origin": ORIGIN}) as ws:
        receive_until(ws, "frame")
        engine.broken = True
        assert "animation loop" in receive_until(ws, "error")["message"]


def test_hardware_messages_without_hardware(client):
    with client.websocket_connect("/ws", headers={"origin": ORIGIN}) as ws:
        state = ws.receive_json()
        assert state["hardware"]["available"] is False
        ws.send_json({"type": "hw_arm", "v": 3})
        assert "--hardware" in receive_until(ws, "error")["message"]


# --- command line ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "argv",
    [["--hardware"], ["--port", "COM5"], ["--hardware", "--port", "COM5", "--fake-hardware"]],
)
def test_hardware_flags_are_checked(argv):
    with pytest.raises(SystemExit) as info:
        main(argv)
    assert info.value.code == 2


def namespace(tmp_path, **kwargs):
    defaults = dict(
        hardware=False, port=None, fake_hardware=False, calibration=tmp_path / "missing.json",
        motion_config=MOTION_CONFIG_PATH,
    )
    return argparse.Namespace(**defaults | kwargs)


def test_hardware_needs_a_complete_calibration(tmp_path, capsys):
    with pytest.raises(SystemExit) as info:
        build_outputs(namespace(tmp_path, hardware=True, port="COM5"), argparse.ArgumentParser())
    assert info.value.code == 1
    assert "calibrated" in capsys.readouterr().err


def test_fake_hardware_falls_back_to_a_placeholder_calibration(tmp_path):
    limiter, hardware = build_outputs(namespace(tmp_path, fake_hardware=True), argparse.ArgumentParser())
    assert hardware.status()["simulated"] is True
    assert limiter.max_speed == 1.5  # 30 mm/s over the placeholder's 20 mm


def test_limits_use_the_calibrated_travel(tmp_path):
    path = tmp_path / "calibration.json"
    positions = [PositionCalibration(p, p, 1000.0, 2000.0, 0.0, 10.0 + p) for p in range(8)]
    save_calibration(path, Calibration(tuple(positions)))  # shared range 0-10 mm
    limiter, _ = build_outputs(namespace(tmp_path, fake_hardware=True, calibration=path), argparse.ArgumentParser())
    assert limiter.max_speed == 3.0  # 30 mm/s over 10 mm


def test_simulation_only_has_no_hardware(tmp_path):
    limiter, hardware = build_outputs(namespace(tmp_path), argparse.ArgumentParser())
    assert hardware is None
    assert limiter.max_speed == 1.5


def test_bad_motion_config_stops_the_server(tmp_path, capsys):
    bad = tmp_path / "motion.json"
    bad.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit) as info:
        build_outputs(namespace(tmp_path, motion_config=bad), argparse.ArgumentParser())
    assert info.value.code == 1
