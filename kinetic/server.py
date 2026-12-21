"""Simulator server: streams engine frames over a local WebSocket and applies browser control messages.

Run with  python -m kinetic.server  and open the printed URL. See guide §2.
"""

import argparse
import asyncio
import contextlib
import json
from collections import deque
from pathlib import Path

import uvicorn
from fastapi import FastAPI, WebSocket
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles

from kinetic.engine import Engine, run_loop
from kinetic.protocol import ProtocolError, apply_message, error_message, state_message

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


def create_app(*, origins, engine=None, rate_hz=25.0, static_dir=WEB_DIST):
    engine = engine if engine is not None else Engine()
    clients = set()

    def emit(frame):
        text = json.dumps(frame.to_message())
        for client in clients:
            client.push_frame(text)

    def handle(text, client):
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
        try:
            apply_message(engine, message)
        except ProtocolError as e:
            request = message.get("type") if isinstance(message, dict) else None
            client.push(error_message(str(e), request if isinstance(request, str) else None))
            return
        state = state_message(engine)
        for other in clients:
            other.push(state)

    @contextlib.asynccontextmanager
    async def lifespan(app):
        loop_task = asyncio.create_task(run_loop(engine, emit, rate_hz))
        yield
        loop_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await loop_task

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
        client.push(state_message(engine))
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


def main():
    parser = argparse.ArgumentParser(description="Kinetic display simulator server, bound to localhost.")
    parser.add_argument("--http-port", type=int, default=DEFAULT_HTTP_PORT, help="web port (default %(default)s)")
    args = parser.parse_args()
    app = create_app(origins=allowed_origins(args.http_port))
    print(f"Simulator: http://{HOST}:{args.http_port}/")
    if not WEB_DIST.is_dir():
        print(NOT_BUILT)
    uvicorn.run(app, host=HOST, port=args.http_port)


if __name__ == "__main__":
    main()
