# Kinetic Display

Software for a programmable kinetic display: an animation engine, a browser simulator and, later, a USB driver for an eight-actuator prototype. Everything runs natively on macOS and Windows.

- Design guide: [doc/Kinetic_Display_Prototype_EN_revised.md](doc/Kinetic_Display_Prototype_EN_revised.md)
- Milestones and status: [doc/implementation_plan.md](doc/implementation_plan.md)

## Requirements

- Python 3.13 (`.python-version`)
- Node.js 26 LTS (`web/.nvmrc`)

## Python setup and tests

macOS:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest
```

Windows (PowerShell):

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest
```

## Run the simulator

Build the web app once, from `web/` on either OS (use `npm.cmd` if PowerShell blocks `npm`):

```bash
npm ci
npm run build
```

Then start the server from the repository root and open <http://127.0.0.1:8765/>:

```bash
.venv/bin/python -m kinetic.server
```

On Windows, run `.\.venv\Scripts\python.exe -m kinetic.server`. The server listens on localhost only; `--http-port` changes the port. Hardware output isn't available yet (M4).

## Develop the web app

Run the server as above, then start Vite from `web/` and open <http://localhost:5173/>. Vite reloads the page on every change and forwards `/ws` to the server on port 8765.

```bash
npm run dev
```

`npm test` runs the front-end tests (Vitest).

## Layout

```text
kinetic/   Python package
  engine.py    Frame contract, wave, ripple and manual effects, phase accumulator, fixed-rate loop
  protocol.py  browser ↔ engine messages, with validation
  server.py    local WebSocket server; serves web/dist
tests/     pytest suite
web/       Vite + TypeScript + Three.js simulator
doc/       design guide and implementation plan (doc/deprecated/ holds the first drafts)
```
