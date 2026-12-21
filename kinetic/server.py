"""Simulator server: streams engine frames over a local WebSocket and applies browser control messages.

Run with  python -m kinetic.server  and open the printed URL. See guide §2.
"""

import argparse
import asyncio
import contextlib
import functools
import json
import logging
from collections import deque
from pathlib import Path

import uvicorn
from fastapi import FastAPI, WebSocket
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles

from kinetic.calibration import DEFAULT_PATH as CALIBRATION_PATH
from kinetic.calibration import Calibration, CalibrationError, PositionCalibration, load_calibration
from kinetic.engine import Engine, run_loop
from kinetic.fakeserial import ErrorRegister, FakeSerial
from kinetic.hardware import ARMED_STATES, REALTIME_TIMEOUT_S, HardwareOutput
from kinetic.maestro import CHANNELS, open_maestro
from kinetic.motion import DEFAULT_CONFIG_PATH as MOTION_CONFIG_PATH
from kinetic.motion import MotionConfigError, load_motion_config
from kinetic.protocol import ProtocolError, apply_message, error_message, state_message

log = logging.getLogger(__name__)

HOST = "127.0.0.1"
DEFAULT_HTTP_PORT = 8765
VITE_DEV_PORT = 5173
WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"
NOT_BUILT = "The web app isn't built yet. Run  npm run build  in web/, or use the Vite dev server (npm run dev)."


def allowed_origins(http_port):
    """Pages allowed to open the WebSocket: this server's and the Vite dev server's, by either local name."""
    return {f"http://{host}:{port}" for host in ("localhost", "127.0.0.1") for port in (http_port, VITE_DEV_PORT)}


class _WebApp(StaticFiles):
    """The built web app. Pages are rechecked on every load, so a rebuild shows up on reload; the
    bundles have content hashes in their names and can be cached."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        if response.media_type == "text/html":
            response.headers["Cache-Control"] = "no-cache"
        return response


class _Client:
    """One browser connection.

    Frames replace each other, so a client that falls behind gets only the latest one. State and
    error messages are all delivered, in order, before the next frame.
    """

    def __init__(self, websocket):
        self.websocket = websocket
        self.frame = None
        self.messages = deque()
        self.wake = asyncio.Event()

    def push_frame(self, text):
        self.frame = text
        self.wake.set()

    def push(self, message):
        self.messages.append(json.dumps(message))
        self.wake.set()

    async def send_forever(self):
        while True:
            await self.wake.wait()
            self.wake.clear()
            while self.messages:
                await self.websocket.send_text(self.messages.popleft())
            if self.frame is not None:
                text, self.frame = self.frame, None
                await self.websocket.send_text(text)


def create_app(*, origins, engine=None, limiter=None, hardware=None, rate_hz=25.0, static_dir=WEB_DIST):
    """The server app. Every engine frame goes through the motion limiter; the limited frame is what
    the browser shows and, with a hardware output, what the hardware is sent."""
    engine = engine if engine is not None else Engine()
    limiter = limiter if limiter is not None else load_motion_config().limiter()
    clients = set()
    controller = None  # the client that armed the hardware; if it goes away, the hardware stops
    loop_error = None  # set if the animation loop stopped; told to every browser, new ones too

    def hardware_status():
        return hardware.status() if hardware is not None else None

    def broadcast_state():
        state = state_message(engine, hardware)
        for client in clients:
            client.push(state)

    def emit(frame):
        before = hardware_status()
        target = hardware.target(frame) if hardware is not None else frame
        limited = limiter.step(target)
        engine.show(limited)  # manual mode starts from what is on screen
        if hardware is not None:
            hardware.output(limited)
            if hardware_status() != before:
                broadcast_state()
        text = json.dumps(limited.to_message())
        for client in clients:
            client.push_frame(text)

    def handle(text, client):
        nonlocal controller
        if text is None:
            client.push(error_message("Messages must be JSON text"))
            return
        try:
            message = json.loads(text)
        except (ValueError, RecursionError):
            # ValueError covers bad JSON and integers past Python's digit limit;
            # RecursionError covers nesting deeper than the decoder allows.
            client.push(error_message("Messages must be valid JSON"))
            return
        before = hardware_status()
        try:
            apply_message(engine, message, hardware)
        except ProtocolError as e:
            request = message.get("type") if isinstance(message, dict) else None
            client.push(error_message(str(e), request if isinstance(request, str) else None))
            if hardware_status() != before:  # a failed arm records why
                broadcast_state()
            return
        if message["type"] == "hw_arm":
            controller = client
        broadcast_state()

    def client_left(client):
        nonlocal controller
        if client is not controller:
            return
        controller = None
        if hardware.state in ARMED_STATES:
            log.warning("The browser that armed the hardware disconnected: stopping")
            hardware.stop()
            broadcast_state()

    async def supervised_loop():
        """The animation loop. If it fails, frames stop, so the hardware goes Off at once, latched."""
        nonlocal loop_error
        try:
            await run_loop(engine, emit, rate_hz)
        except Exception as e:  # cancellation is not an Exception, so shutdown passes through
            log.exception("The animation loop stopped")
            loop_error = f"The animation loop stopped ({e}); no more frames. Restart the server."
            if hardware is not None:
                hardware.fail(loop_error)
            for client in clients:
                client.push(error_message(loop_error))
            broadcast_state()

    @contextlib.asynccontextmanager
    async def lifespan(app):
        loop_task = asyncio.create_task(supervised_loop())
        try:
            yield
        finally:
            loop_task.cancel()
            try:
                with contextlib.suppress(asyncio.CancelledError):
                    await loop_task
            finally:
                if hardware is not None:
                    hardware.disconnect()  # shutting down: every channel off, port closed

    app = FastAPI(lifespan=lifespan)

    @app.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket):
        origin = websocket.headers.get("origin")
        if origin is not None and origin not in origins:
            # Browsers let any site open a WebSocket to localhost; only our own pages may (guide §2).
            await websocket.close(code=1008)
            return
        await websocket.accept()
        client = _Client(websocket)
        client.push(state_message(engine, hardware))
        if loop_error is not None:
            client.push(error_message(loop_error))
        clients.add(client)
        sender = asyncio.create_task(client.send_forever())
        try:
            while True:
                event = await websocket.receive()
                if event["type"] == "websocket.disconnect":
                    break
                handle(event.get("text"), client)
        finally:
            clients.discard(client)
            client_left(client)
            sender.cancel()
            # The sender may also have stopped with a send error once the socket closed.
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await sender

    if Path(static_dir).is_dir():
        app.mount("/", _WebApp(directory=static_dir, html=True), name="web")
    else:

        @app.get("/", response_class=PlainTextResponse)
        async def not_built():
            return NOT_BUILT

    return app


def placeholder_calibration():
    """For --fake-hardware before the row is calibrated: channel p at position p, 1000-2000 us, 0-20 mm."""
    return Calibration(tuple(PositionCalibration(p, p, 1000.0, 2000.0, 0.0, 20.0) for p in range(CHANNELS)))


def simulated_maestro():
    """A stand-in Maestro for --fake-hardware: answers Get Errors with a clear register, keeps no log."""
    return FakeSerial(replies={b"\xa1": ErrorRegister()}, record=False)


def build_outputs(args, parser):
    """The limiter and, with --hardware or --fake-hardware, the hardware output."""
    try:
        motion = load_motion_config(args.motion_config)
    except (MotionConfigError, OSError) as e:
        parser.exit(1, f"Invalid motion config {args.motion_config}: {e}\n")
    if not (args.hardware or args.fake_hardware):
        return motion.limiter(), None
    try:
        calibration = load_calibration(args.calibration)
    except FileNotFoundError:
        calibration = None
    except (CalibrationError, OSError) as e:
        parser.exit(1, f"Invalid calibration file {args.calibration}: {e}\n")
    if calibration is None or not calibration.complete:
        if args.hardware:
            parser.exit(1, f"--hardware needs all eight positions calibrated in {args.calibration}\n")
        log.warning("No complete calibration in %s: --fake-hardware uses a placeholder", args.calibration)
        calibration = placeholder_calibration()
    lo, hi = calibration.shared_range_mm
    limiter = motion.limiter(travel_mm=hi - lo)
    if args.hardware:
        open_port = functools.partial(open_maestro, args.port, timeout=REALTIME_TIMEOUT_S)
    else:
        open_port = simulated_maestro
    hardware = HardwareOutput(
        open_port=open_port,
        calibration=calibration,
        limiter=limiter,
        rest_height=motion.rest_height,
        arm_stagger_s=motion.arm_stagger_s,
        simulated=args.fake_hardware,
    )
    return limiter, hardware


def main(argv=None):
    parser = argparse.ArgumentParser(description="Kinetic display simulator server, bound to localhost.")
    parser.add_argument("--http-port", type=int, default=DEFAULT_HTTP_PORT, help="web port (default %(default)s)")
    parser.add_argument("--hardware", action="store_true", help="allow arming the Maestro on --port")
    parser.add_argument("--port", help="the Maestro Command Port, with --hardware; see python -m kinetic.ports")
    parser.add_argument("--fake-hardware", action="store_true", help="run the hardware controls against a fake Maestro")
    parser.add_argument("--calibration", type=Path, default=CALIBRATION_PATH, help="calibration file")
    parser.add_argument("--motion-config", type=Path, default=MOTION_CONFIG_PATH, help="motion config file")
    args = parser.parse_args(argv)
    if args.hardware and not args.port:
        parser.error("--hardware needs --port <port>; nothing picks a port automatically")
    if args.port and not args.hardware:
        parser.error("--port only applies with --hardware")
    if args.hardware and args.fake_hardware:
        parser.error("use --hardware or --fake-hardware, not both")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    limiter, hardware = build_outputs(args, parser)
    app = create_app(origins=allowed_origins(args.http_port), limiter=limiter, hardware=hardware)
    print(f"Simulator: http://{HOST}:{args.http_port}/")
    if hardware is not None:
        print("Hardware: " + ("fake Maestro" if args.fake_hardware else f"Maestro on {args.port}") + ", disconnected")
    if not WEB_DIST.is_dir():
        print(NOT_BUILT)
    uvicorn.run(app, host=HOST, port=args.http_port)


if __name__ == "__main__":
    main()
