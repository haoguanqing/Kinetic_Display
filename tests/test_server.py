import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from kinetic.server import allowed_origins, create_app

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
        ws.send_json({"type": "set_grid", "v": 2, "rows": 3, "cols": 5})
        state = receive_until(ws, "state", lambda m: m["rows"] == 3)
        assert state["cols"] == 5
        frame = receive_until(ws, "frame", lambda m: m["rows"] == 3)
        assert (frame["cols"], len(frame["heights"])) == (5, 15)


def test_state_changes_reach_every_client(client):
    with client.websocket_connect("/ws", headers={"origin": ORIGIN}) as a:
        with client.websocket_connect("/ws", headers={"origin": ORIGIN}) as b:
            receive_until(b, "state")
            a.send_json({"type": "pause", "v": 2})
            assert receive_until(b, "state")["playing"] is False


@pytest.mark.parametrize(
    ("text", "want_request"),
    [('{"type": "dance", "v": 2}', "dance"), ("not json", None), ('{"type": "play", "v": 2', None)],
)
def test_invalid_message_gets_an_error(client, text, want_request):
    with client.websocket_connect("/ws", headers={"origin": ORIGIN}) as ws:
        ws.send_text(text)
        error = receive_until(ws, "error")
        assert error["request"] == want_request
        assert error["message"]


MALFORMED = {
    "type is a list": '{"type": [], "v": 2}',
    "type is an object": '{"type": {}, "v": 2}',
    "321-digit integer": (
        '{"type": "set_effect", "v": 2, "effect": "wave", "params": {"travel_speed": ' + "9" * 321 + "}}"
    ),
    "integer past Python's digit limit": (
        '{"type": "set_effect", "v": 2, "effect": "wave", "params": {"travel_speed": ' + "9" * 5000 + "}}"
    ),
    "nested past the decoder's depth limit": "[" * 100_000 + "]" * 100_000,
}


@pytest.mark.parametrize("text", MALFORMED.values(), ids=MALFORMED.keys())
def test_connection_survives_malformed_messages(client, text):
    with client.websocket_connect("/ws", headers={"origin": ORIGIN}) as ws:
        ws.send_text(text)
        assert receive_until(ws, "error")["message"]
        ws.send_json({"type": "pause", "v": 2})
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
