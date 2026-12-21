# Programmable Kinetic Display

The goal is a wall-mounted kinetic mirror for a living room. A camera sees a person, software separates their silhouette from the background locally, and a physical surface moves to reproduce their pose. Slow waves and ripples are other things the same display can do.

This repo contains the animation engine, browser simulator and USB driver for a single row of eight actuators. Everything runs natively on macOS and Windows. The camera experiment belongs in the simulator first. Camera input and a full physical panel are still future work.

- Start with the [project brief](doc/project_brief.md) for the intended experience, constraints and preferred portrait layout.
- Resume the [hardware discussion](doc/hardware_handoff.md) with the SG90 linear mechanism, tile wiring, power choices and cost estimates.
- Explore the [brainstorm](doc/brainstorm.md) for hardware options, trade-offs and experiments.
- Use the [design guide](doc/Kinetic_Display_Prototype_EN_revised.md) for the current prototype.
- See the [implementation plan](doc/implementation_plan.md) for software milestones and status.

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

On Windows, run `.\.venv\Scripts\python.exe -m kinetic.server`. The server listens on localhost only; `--http-port` changes the port. Every frame goes through the motion limiter, whose limits and rest pose are in `config/motion.json`.

### Drive the row from the simulator

Start the server with `--hardware --port <port>`. It needs all eight positions in `calibration/calibration.json`. The Hardware panel then shows Arm, Stop and Disconnect; nothing moves until you press Arm.

```bash
.venv/bin/python -m kinetic.server --hardware --port <port>
```

- **Arm** connects, then switches the channels on one at a time at the rest pose. Once armed, the row holds the rest pose until you press **Play**.
- **Stop** ramps to the rest pose and holds it. **Disconnect** turns every channel off and closes the port. The grid can only be changed while disconnected.
- On a controller error, serial timeout, write failure or long gap between commands, the server attempts to turn every channel off at once. The panel shows the reason until you arm again. The driver cannot detect a mechanically jammed servo.
- If the browser tab that armed the row closes, the server stops the row.

`--fake-hardware` runs the same controls against a stand-in controller, so you can try them without the Maestro.

## Hardware tools

These talk to a Pololu Mini Maestro that has already been set up on Windows with Pololu's Control Center (guide §5). Each one needs `--port`; nothing picks a port for you. On Windows, run them with `.\.venv\Scripts\python.exe` in place of `.venv/bin/python`.

List the serial ports that belong to Pololu devices. Each Maestro shows two; pass its Command Port:

```bash
.venv/bin/python -m kinetic.ports
```

Bench test channel 0 with verified pulses, unloaded and mechanically clear (guide §6):

```bash
.venv/bin/python -m kinetic.bench --port <port> --low-us <low> --center-us <center> --high-us <high>
```

Calibrate one actuator with the jog tool. It stays within `--min-us` and `--max-us` (use the channel's Control Center limits, or tighter ones), re-sends the target every 100 ms, and turns pulses off when it exits. Type `help` at its prompt for the commands. `mark retracted <mm>`, `mark extended <mm>` and the optional `mark mid <mm>` record the current pulse with the height you measured from the datum, and `save` writes them into `calibration/calibration.json`:

```bash
.venv/bin/python -m kinetic.jog --port <port> --channel 0 --position 0 --start-us 1500 --min-us <min> --max-us <max>
```

Pulses are whole quarter-microseconds (multiples of 0.25 µs), as the Maestro takes them. Jog refuses to start if `--channel` and `--position` disagree with the channel map already in the calibration file; after rewiring, fix those entries by hand first. Both tools check the Maestro's error register before every target they send; any error once moving, a serial timeout included, stops the tool, and you restart it after finding the cause. If a tool can't turn the pulses off when it exits, it prints a warning and exits with status 1: switch off servo power. The file format is described at the top of `kinetic/calibration.py`.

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
  maestro.py   Maestro commands: Set Target, Set Multiple Targets, Get Errors
  calibration.py  calibration file, channel map, shared range, height → mm → µs
  ports.py     lists Pololu serial ports
  bench.py     single-channel bench test
  jog.py       calibration jog tool
  fakeserial.py  stand-in serial port for tests and --fake-hardware
  motion.py    motion limiter and motion config
  hardware.py  hardware output: arm/stop state machine and per-tick writes
  jsonfile.py  strict reading of the committed JSON files
calibration/  measured calibration data (written by the jog tool)
config/       motion.json: speed and acceleration limits, rest pose, arming stagger
tests/     pytest suite
web/       Vite + TypeScript + Three.js simulator
doc/       project brief, hardware handoff, brainstorm, prototype guide and software plan
```
