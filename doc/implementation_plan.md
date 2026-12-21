# Implementation plan (software)

This file defines the software milestones for this repo: their order and when each is done. The design and requirements live in [Kinetic_Display_Prototype_EN_revised.md](Kinetic_Display_Prototype_EN_revised.md), called "the guide" below. If the milestones change, change them here, not in other docs. Update the status column as milestones land.

**Scope:** this repo covers software only. Hardware assembly, wiring and calibration happen outside it. Two things link the hardware work to the repo:

- The single-actuator hardware work needs the bench and jog tools from M3 before it can run our scripts.
- The measured calibration data and the controller settings file are committed here (guide §5).

## Working rules

- Work on the long-lived `dev` branch. Push `dev`, open a pull request from `dev` into `main`, and merge it with a merge commit. Details are in `AGENTS.md`.
- Write tests first for engine, limiter, protocol and driver code.
- CI must pass on macOS and Windows before merging.
- Only the server started with `--hardware --port <port>` (guide §2) and the bring-up tools `kinetic.bench` and `kinetic.jog` (guide §5–6) move hardware, each with an explicit `--port`. Tests use FakeSerial and never open a real port.

## Milestones

| # | Milestone | Status |
| --- | --- | --- |
| M1 | Repo setup, Frame contract, animation engine | Done: CI passed on macOS and Windows |
| M2 | Interactive simulator | In progress: works on macOS; needs a run on the Windows PC |
| M3 | Hardware driver against FakeSerial | Done: CI passed on macOS and Windows |
| M4 | Motion limiter, hardware output, fault handling | In review: tests pass on macOS; awaiting CI on the pull request |
| M5 | Fabric view | Not started |

### M1 · Repo setup, Frame contract, animation engine

- Repo setup: the `kinetic/` package, pinned `requirements.txt`, pytest, `.gitignore`, `.gitattributes` and `.python-version`, plus a README and a repo `AGENTS.md`.
- `web/`: a Vite + TypeScript + Three.js app with its lockfile and `.nvmrc`. An empty page is enough for now.
- CI: GitHub Actions on macOS and Windows, running pytest and the frontend build.
- The engine (guide §2):
  - Frame type and validation.
  - `wave_frame` and the phase accumulator.
  - A fixed-rate loop on a monotonic clock.
- Decided: Python 3.13 and Node.js 26 LTS.

**Done when:**

- CI passes on both OSes.
- Unit tests cover the grid sizes and invalid values listed in guide §6.
- The loop is tested with a fake clock.

### M2 · Interactive simulator

Start with a minimal end-to-end version: the server streams frames and the browser draws a 1 × 8 row. Run it on both machines before adding the rest.

- WebSocket server (FastAPI/Uvicorn), bound to localhost, with the `Origin` check. It serves `web/dist` once built.
- Control protocol from guide §2: `set_effect`, `play`/`pause`, `set_grid` and `set_pixels` in; `frame`, `state` and `error` out. Hardware messages are refused until M4.
- Three.js grid built from rows and cols: heads, stems, directional lighting, orbit camera and side view.
- Controls: play/pause, speed, amplitude, grid size and manual height per pixel.
- Added after the M2 merge: the wave controls use standard wave terms (wavelength, travel speed, amplitude, offset, direction), and a ripple effect with a movable centre (guide §2).

**Done when:** the simulator acceptance criteria in guide §7 pass, except the fabric view and the motion limiter. They must pass at 1 × 8, 8 × 8, 16 × 16 and one non-square grid, on both the Mac and the Windows PC.

### M3 · Hardware driver against FakeSerial

This does not depend on M2. It can run alongside M2, and must be ready by the time single-actuator hardware work wants to run our scripts.

- `maestro.py`: the Set Target, Set Multiple Targets and Get Errors commands (guide §6).
- Calibration: the file schema and loader, the channel map, the shared range, and the height → mm → µs mapping (guide §5–6).
- Port listing filtered by Pololu's USB vendor ID. An explicit `--port` is always required.
- `python -m kinetic.bench` and `python -m kinetic.jog`.
- FakeSerial, which records writes and returns scripted replies.
- Decided:
  - Calibration lives in `calibration/calibration.json`; its schema is in `kinetic/calibration.py`. Positions may be missing while calibrating; the full-row mapping needs all eight.
  - There's no port file: `--port` is given on every run.
  - The jog tool takes typed commands, so it needs no OS-specific keyboard code. It records endpoints with `mark` and writes them with `save`.
  - Ports are filtered on Pololu's vendor ID, 0x1FFB, only.

**Done when:**

- Tests for exact packet bytes, the height mapping and input validation pass.
- `bench` and `jog` run end to end against FakeSerial.

### M4 · Motion limiter, hardware output, fault handling

- Motion limiter between the engine and both outputs, including the ramp to a new effect's first frame (guide §2).
- Hardware output:
  - Accepts only 1 × 8 frames.
  - Sends one Set Multiple Targets per frame.
  - Keeps re-sending the held target while paused.
- Arm/stop state machine (guide §6), with the `--hardware --port` server flag, the `hw_arm` and `hw_stop` messages, and `set_grid` refused while armed.
- Fault handling: write failures, invalid frames and errors reported by Get Errors switch every channel Off, leading to Off or Disconnected.
- Decided:
  - Motion settings live in the committed `config/motion.json`: speed and acceleration limits in mm (placeholders, 30 mm/s and 300 mm/s², to be measured before real hardware), the rest height (0), the arming stagger (0.5 s) and the travel used in simulation (20 mm). With hardware, the limits are converted over the calibrated shared range.
  - The limiter also runs in simulation, and acts on at most 0.1 s per tick, so a stalled loop cannot become a jump. It brakes before both ends of travel and lands exactly on stationary targets.
  - States: disconnected, arming, armed, running, paused, stopping, stopped and off. Armed holds the rest pose until an explicit play. `hw_disconnect` was added and the protocol is version 3; `state.hardware` reports `available`, `state`, `error`, `armed_channels` and `simulated`.
  - Faults never ramp; they switch everything Off and stay latched until a successful arm. Any Get Errors bit during a session is a fault, the serial timeout included. A gap of more than 0.25 s between sends is a fault too.
  - Serial I/O stays synchronous in the tick, with 50 ms read and write timeouts. Slow transactions and missed tick deadlines are logged. Measure the latency on both OSes before deciding on a worker thread.
  - If the browser that armed the hardware disconnects, the hardware stops. If the animation loop itself stops, the hardware goes Off at once and every browser is told.
  - Manual mode starts from the limited frame on screen, not the engine's own last frame. `--fake-hardware` runs the whole state machine against a stand-in controller, using a placeholder calibration until the row is calibrated.

**Done when:**

- A full 1 × 8 session against FakeSerial (arm, run, pause, stop) produces the expected byte stream.
- Non-1 × 8 frames cause zero writes.
- The fault and state tests listed in guide §6 pass.

### M5 · Fabric view

This can start any time after M2. Move it earlier if a physical surface test is coming up, since it helps interpret the results.

- A tensioned-membrane model relaxed on a fine grid (guide §2). Resting fabric can only be pushed up by the heads; fastened fabric is pinned to each head.
- The three fabric variants from guide §7.

**Done when:** with a 1 × 8 wave, the resting fabric anchored at the row ends visibly bridges over the valleys, and the fastened fabric follows every head.

## Not scheduled

- More effects, such as moving highlights.
- Performance work for large grids: InstancedMesh, and benchmarks on both machines.
- Rules for more than one browser tab.
- Splitting the guide into README, architecture and bring-up docs (guide §1).
- Hardware frame rate (25 or 50 Hz) and stop behavior (hold or Off). Hardware tests decide these; the result is then set in config here.
