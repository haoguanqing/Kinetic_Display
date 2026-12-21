# Programmable Kinetic Display

Configurable 2D simulator + eight-actuator physical prototype · Development guide · Revised December 2026

This revises the first draft, which is kept in `doc/deprecated/`. This English file is now the source of truth. Regenerate the Chinese version from it once the plan is stable.

### Changes from the first draft

- **Fabric:** a fabric that only rests on the heads cannot follow valleys. How the fabric is held down is now the main variable of the surface experiment, and the simulator models it (§2, §7).
- **Calibration:** heights map to a shared millimetre range, not to each actuator's own full range (§5, §6).
- **Animation clock:** speed uses a phase accumulator, so speed changes do not make the wave jump. `wave_frame` gains amplitude and offset (§2).
- **New design pieces:** a browser-to-engine control protocol, a shared motion limiter, a hardware arm/stop sequence and a WebSocket origin check (§2, §6).
- **Maestro features:** the serial timeout acts as a watchdog against a crashed or hung program. Also Set Multiple Targets, Get Errors, and endpoint limits stored on the controller (§5, §6).
- **Stages:** new Stage A2 builds the hardware driver against a fake serial port. Stage B no longer waits for Stage A (§1).
- **Repository:** package layout, pinned versions, `.gitattributes`, CI on macOS and Windows (§1).
- **Shopping list:** two spare actuators, a slow-blow fuse, and a terminal block to verify (§3).
- **Open decisions** are collected in §8.

## 1. Project background and design goal

The project began with interactive mechanical mirrors: a camera observes a visitor and a physical grid changes its surface to form a silhouette. Instead of reproducing a flip-dot mirror, the goal is an original kinetic home-art object with a surface that physically rises and falls. Traveling waves, ripples, shifting highlights and sculptural relief are the first visual effects to explore.

A fully articulated pixel could translate and tilt independently, but multiple motors and joints would greatly increase mechanical complexity. The first prototype uses one linear actuator per pixel. Relative heights can later create apparent or passive tilt through a stretchable surface; active pitch and roll are not required.

### Prototype boundaries

- **Physical prototype:** Eight independently commanded actuators in a single straight row (1 × 8), approximately 20 mm nominal travel per Kitronik unit. Actual usable travel must be measured; it may be less. [1–2]
- Start with manual control and repeatable wave animations, then optionally test a smooth flexible membrane over rounded pixel heads.
- Prioritize visual quality and a satisfying demonstration over noise or long-duty-cycle operation. Run only short, supervised tests.
- **Software simulator:** Configurable two-dimensional grid from day one. Default to 1 × 8 to match the physical prototype, but also support 8 × 8, 16 × 16 and other practical dimensions. It is not an eight-actuator-only tool. Its physical defaults (head spacing, travel, speed limits) come from measurements of the real kit, so larger simulated grids say something useful about a possible future build.
- No camera, person segmentation, independent tilt, final enclosure, custom PCB, or larger **physical** array in this phase. No Raspberry Pi is necessary.
- **Orientation (open decision, §8):** wall-mounted or tabletop is not yet decided. It changes the load on the actuators (a side load on the acrylic rack when wall-mounted), how a fabric sags, the lighting, and what happens when the servos go limp.

### Cross-platform development and debugging (required)

All project-owned software must run natively on both macOS and Windows: the animation engine, browser simulator, tests, local server and USB serial driver. Use the Mac primarily for development and the Windows PC for hardware debugging, while keeping the ability to run the same workflow on either machine. No OS-specific fork of the source code, WSL, VM or Raspberry Pi is required.

| Capability | macOS | Windows |
| --- | --- | --- |
| Python engine, server, automated tests | Native Python + same dependencies | Native Python + same dependencies |
| Three.js simulator | Modern browser + Node.js | Modern browser + Node.js |
| USB control of configured Maestro | pySerial, USB Command Port | pySerial, USB Command Port |
| Calibration jog tool (Stage A2) | Python, after one-time setup | Python, after one-time setup |
| Initial Maestro configuration, firmware and vendor GUI | No native Pololu Control Center | Perform on Windows with Pololu Control Center |

Pololu supports Mac USB virtual serial ports after the controller is configured on Windows or Linux. For macOS 10.11 or later the board needs firmware 1.03 or later. Use Windows for this one-time setup, including firmware verification; settings are stored on the controller. Verify USB communication on both of the actual computers after delivery. [13–15]

**Shared repository:** Use Git for source, tests, calibration data, controller settings and dependency manifests.

- **Versions:** pin one Python 3 minor version and one Node.js LTS version. Record them in `.python-version` and `web/.nvmrc`, and set `engines` in `package.json`.
- **Dependencies:** pin exact Python dependency versions, or use a lockfile, and commit the frontend lockfile. Rebuild local environments per machine. Do not copy `.venv` or `node_modules` across operating systems.
- **Line endings:** add a `.gitattributes` with `* text=auto eol=lf`, so Windows checkouts do not convert JSON, Python and calibration files to CRLF.
- **Code style:** use `pathlib` for paths and UTF-8 for data files. All Python code lives in one package (`kinetic/`, a placeholder name) and runs with `python -m`, so there are no loose scripts and no OS-specific shell scripts.
- **Keep out of Git:** virtual environments, generated files and machine-local serial port settings.

Once the project scaffold and its `requirements.txt` exist, run these commands from the repository root:

**macOS (Terminal):**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest
.venv/bin/python -m serial.tools.list_ports -v
.venv/bin/python -m kinetic.server
```

**Windows (PowerShell):**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m serial.tools.list_ports -v
.\.venv\Scripts\python.exe -m kinetic.server
```

Use the pinned Python version on each machine. The requirements should include the chosen server stack, pySerial and pytest or an equivalent test framework.

For the frontend, once the Vite scaffold and lockfile exist, run `npm ci` and `npm run dev` in the `web/` directory on either OS. Use `npm.cmd` if PowerShell blocks npm's script shim. `npm run build` produces `web/dist`, which the Python server serves directly. The hardware PC can then run the simulator with one Python command, without the Vite dev server. The same browser URL and WebSocket protocol apply on both OSes. These are planned project commands, not an existing repository.

For the hardware driver, discover the serial device at runtime and accept an explicit `--port` argument. List candidate ports filtered by Pololu's USB vendor ID, with their descriptions, but still require `--port`. Never automatically choose the first serial port and start moving hardware. Calibration belongs to the actuator/board, not the computer; store it separately from the machine-specific port identifier.

**Continuous integration:** run a GitHub Actions matrix on macOS and Windows runners. Each run installs from the lockfiles, runs pytest and builds the frontend. This checks the cross-platform requirement on every push. Hardware tests stay manual.

**Documentation:** once code exists, split this guide into:

- a README (quickstart)
- `docs/architecture.md` (Frame and control protocol)
- `docs/hardware-bringup.md` (the procedures in §4–6)
- a bench log (measurements, calibration history, incidents)

Code samples in this guide then move into the code and tests.

### Development sequence

| Stage | Deliverable | Needs |
| --- | --- | --- |
| A · Software first | Cross-platform browser 3D simulator with configurable 2D grids, repeatable waves, manual controls, motion limiter and optional fabric view. | — |
| A2 · Hardware driver in software | Maestro output, calibration file loader, arm/stop sequence and jog tool, all tested against FakeSerial. | Frame contract from A |
| B · One real actuator | Configure the Maestro on Windows; assemble, wire and calibrate channel 0. | Parts, Windows PC |
| C · Eight real actuators | Mount eight units, calibrate each, select the 1 × 8 layout and drive the row through the A2 driver. | A, A2, B |
| D · Surface experiment | Compare exposed heads with stretch fabric: resting and fastened variants. | C |

Start a stage once the stages it needs work on their own. B needs only the parts and the Windows PC, so it can run alongside A and A2 (§8). This guide is a proposed build plan, not a tested hardware design.

The software in Stages A and A2 is split into milestones M1–M5 in [implementation_plan.md](implementation_plan.md), which sets the order of software work in this repository.

## 2. Software first: browser simulator

Build a lightweight virtual prototype while waiting for parts. Use Three.js for a browser view and a small Python process for the animation engine and the USB driver. The simulator shows the targets the hardware would be sent, after the motion limiter. It is not a physics simulation of the servos or a claim about actual actuator performance. [11]

### Coordinate conventions

- **Rows and columns:** row 0 is the top row and column 0 the leftmost column, both as seen by the viewer.
- **Height:** 0 is fully retracted (toward the base) and 1 fully extended (toward the viewer).
- **Channels:** a channel map in the calibration file assigns channels 0–7 to columns 0–7 of the 1 × 8 row, so rewiring needs no code change.

### Shared output contract

| Layer | Responsibility |
| --- | --- |
| Animation engine | Produces a Frame for the configured grid at a fixed rate: initially 25 Hz (40 ms step). Each pixel is a finite height in [0, 1]. |
| Motion limiter | Limits each pixel's speed and acceleration in mm/s and mm/s², from measured actuator limits. Also ramps from the current pose to the first frame of a new effect or a manual change. Both outputs receive the limited frame, so the simulator shows what the hardware is actually told to do. |
| Simulator output | Publishes the limited frame as JSON over local WebSocket. The browser constructs the grid from its dimensions, maps heights to virtual vertical positions and renders at display refresh rate. |
| Hardware output | Accepts only 1 × 8 frames. Maps heights to the shared mm range, then through the eight per-channel calibrations to µs. Sends one Set Multiple Targets command per frame. |

Use a monotonic clock to measure the time step `dt` between ticks. Schedule ticks against absolute deadlines so the loop does not drift. The engine advances a phase accumulator rather than computing the wave from raw elapsed time. Otherwise, changing the travel speed or wavelength mid-run would make the whole surface jump:

```python
phase = (phase + dt * travel_speed / wavelength) % 1.0   # phase in cycles; heads/s over heads
```

While paused, the phase stops advancing, but the engine keeps sending the same frame every tick. The hardware output needs it as a heartbeat (§6). The engine knows neither Three.js nor the controller. A JSON frame can be as simple as:

```json
{"type": "frame", "v": 2, "seq": 0, "t": 0.0, "rows": 1, "cols": 8,
 "heights": [0.5, 0.85, 1, 0.85, 0.5, 0.15, 0, 0.15]}
```

`Frame` is a grid of desired normalized extension heights, not a servo command.

- **`type` and `v`:** identify the message and the protocol version. The version goes up with any incompatible message change (version 2 introduced the standard wave terms and the ripple). A browser page that gets a different version asks to be reloaded.
- **`seq`:** increases by one per frame, so a client can detect gaps.
- **`rows` and `cols`:** positive integers.
- **`heights`:** exactly `rows * cols` finite numbers in [0, 1]. Row-major index is `row * cols + col` (zero-based).
- **`t`:** elapsed engine time in seconds, from the monotonic clock. It is used for logging and display interpolation.

Validate dimensions, length and all values before delivering a frame.

The browser may choose any practical grid size. A resource limit protects against accidentally allocating an enormous array; the proposed default is at most 4,096 cells (for example 64 × 64). The physical output rejects every layout except 1 × 8 before sending any commands, rather than truncating a larger grid.

### Control protocol (browser → engine)

The engine and the hardware driver live in the Python process, so every control in the browser is a message to it. The browser never changes heights on its own; it displays the frames the engine sends back.

| Message (browser → server) | Purpose |
| --- | --- |
| `set_effect` | Choose the effect (wave, ripple or manual) and its parameters: wavelength, travel_speed, amplitude, offset, direction, and the ripple's center. |
| `play` / `pause` | Start or stop the phase advancing. |
| `set_grid` | Change rows and cols. Refused while hardware is armed. |
| `set_pixels` | Manual mode: set target heights for one or more pixels. Manual control is an engine effect, so the hardware gets it too. |
| `hw_arm` / `hw_stop` / `hw_disconnect` | Arm, stop or disconnect the hardware output. Refused unless the server was started with `--hardware --port <port>` (or `--fake-hardware`, which runs the same state machine against a stand-in controller). |

The server sends three message types to the browser:

- `frame`: the limited frame.
- `state`: current effect, parameters, grid, play state and hardware state.
- `error`: a refused request, with the reason.

Every message carries `type` and `v`. The server validates each incoming message and answers invalid ones with `error`. Proposed: one client controls at a time, and further clients receive frames and state read-only.

### Security

Browsers do not apply the same-origin policy to WebSockets, so any web page open in the browser can try to connect to `ws://localhost:<port>`. Because this server can move hardware:

- Bind to localhost only.
- Reject WebSocket connections whose `Origin` header is not the simulator's own origin (the Vite dev server in development, the Python server otherwise).
- Arm the hardware output only if the server process was started with `--hardware --port <port>`. A browser message alone cannot enable it.

### Wave and ripple

Both effects use standard wave terms. Lengths are in heads (one head is one grid cell):

- **Wavelength λ** (heads): the distance from one crest to the next.
- **Travel speed v** (heads/s): how fast the crests move. The period is λ / v.
- **Amplitude A:** the peak height above and below the offset, as a fraction of travel.
- **Offset:** the height the wave moves about. offset ± A must stay within [0, 1].
- **Direction θ** (degrees, wave only): 0° travels toward higher columns (left to right as the viewer sees it), 90° toward higher rows (back to front).

Both compute height = offset + A · sin(2π(d / λ − phase)), with phase advancing at v / λ cycles per second (above). They differ only in what d is:

- **Wave:** a plane wave, with d = col · cos θ + row · sin θ, the distance along the direction of travel.
- **Ripple:** d is the distance from the ripple's centre, √((row − r₀)² + (col − c₀)²), so the rings spread outward. The centre defaults to the middle of the grid and can be moved to any head. Changing the grid moves it back to the middle.

The defaults, λ = 8 heads and v = 2 heads/s, give one cycle across the 1 × 8 row and a 4 s period. With them, `wave_frame(0.0, 1, 8)` produces the example frame above. Reduce the amplitude or travel speed during initial physical tests. The implementation is `wave_frame` and `ripple_frame` in `kinetic/engine.py`.

The protocol limits:

- λ: 2–1024 heads. A shorter wave can't be shown on the heads.
- v: 0–20 heads/s. At 25 Hz, even the shortest wave then moves less than half a cycle per frame, so it never aliases into backward motion. To reverse the wave, add 180° to the direction.
- A: 0–0.5. Offset: 0–1. Direction: −180° to 180°.

### Implementation starting point

Suggested layout (the package name `kinetic` is a placeholder):

```text
kinetic/
  engine.py       effects, phase accumulator, Frame
  motion.py       speed/acceleration limiter
  outputs.py      output interface, test recorder, FakeSerial
  server.py       WebSocket server and control protocol; serves web/dist when built
  maestro.py      packets, height → µs mapping, arm/stop sequence
  calibration.py  load and validate calibration files
  bench.py        single-channel bench test (§6)
  jog.py          move one channel in small steps, for calibration from either OS
web/              Vite + TypeScript + Three.js renderer
tests/
calibration/      per-actuator calibration data (committed)
hardware/         Maestro settings file saved from Control Center (committed)
```

Suggested stack: Python 3 + FastAPI/Uvicorn (WebSocket service), Vite + TypeScript + Three.js in the browser. On connect, the browser receives the current state and the latest frame. Indicate disconnection and resume on reconnect. Bind the development server to localhost.

Build in this order:

1. `wave_frame`, the phase accumulator and their unit tests.
2. The motion limiter.
3. The local WebSocket with the control protocol and origin check.
4. A configuration-driven 3D grid. Rebuild virtual instances when dimensions change.
5. Side lighting, manual controls, the fabric view and additional effects.

### Browser features

- **Grid view:** movable heads and stems based on grid dimensions. Controls for rows, columns, head spacing and maximum travel. Travel defaults to 20 mm nominal until measured. Head spacing and speed limits come from measurements of the real kit; Kitronik does not publish its dimensions. Orbit camera, directional lighting and side view.
- **Controls:** play/pause, the effect (wave, ripple or manual), wavelength, travel speed, amplitude, offset, direction, the ripple centre, manual per-pixel height control and numeric targets. All of these send control messages.
- **Fabric view (optional):** model the fabric as a tensioned membrane, not as a smooth curve through every head top.
  - Relax it on a fine grid by repeated neighbour averaging, warm-started from the previous frame. Hold the anchors fixed.
  - In "resting" mode, heads can only push the membrane up. In "fastened" mode, the membrane is pinned to each head.
  - Offer the three variants of the §7 experiment. The view should show that a resting fabric anchored only at the row ends bridges over valleys.
- **Smoothing:** the browser may interpolate between consecutive frames for display. The frames are already speed-limited, so this cannot hide motion the hardware could not follow.
- **Hardware safety:** simulator-only by default, with no automatic connection to hardware. Dimensions can change at runtime in simulation. While hardware is armed, the server refuses `set_grid` until the hardware is stopped and disconnected.
- **Large grids:** consider Three.js InstancedMesh or equivalent batched rendering. Keep the resource limit while allowing configurable sizes, and benchmark achievable frame rates on both machines.

Keep rendering and engine separate. A fake output can record frames of any size for tests. The physical driver consumes the same Frame only when a 1 × 8 layout is selected, without changing the animation math.

## 3. Hardware and shopping list

The Kitronik kit already converts rotational servo motion into linear motion through a rack and pinion. The Pololu Mini Maestro is a ready-made USB servo controller: the computer sends position commands, the board generates timing signals, and the servo drives its internal position-control loop. No custom electronics design is needed. [1, 3–4]

| Part / quantity | Purpose and purchasing notes |
| --- | --- |
| 10 × Kitronik 2595 kit | Eight plus two spares. Each includes a 180° FS90 servo and a 5 mm acrylic linkage with about 20 mm travel. Prefer identical units from one batch: cheap servos vary, and their gears can strip. [1–2] |
| 1 × Pololu Mini Maestro 24, #1356 (assembled) | USB-controlled servo outputs, headers installed. The product page does not say whether the servo power terminal block is included: confirm before ordering, or plan to solder one. Use channels 0–7 only. [3] |
| 1 × USB mini-B data cable | Mini-B at board; USB-A or USB-C at computer as appropriate. |
| 1 × regulated 5 V DC, 6 A adapter | Reputable enclosed, safety-certified supply; compatible rated DC connector/harness; no exposed mains. Consider a 5 A slow-blow inline DC fuse on the positive lead. It protects the wiring; a fast fuse would sit right at the 4.8 A estimate for all eight servos stalled (§4). |
| Base, fasteners, standoffs | Rigid nonconductive board, screws, brackets, screwdriver. Secure controller and actuators. |
| Multimeter; rated DC leads | Verify supply voltage and polarity before connecting. Use cables/terminals rated for the intended current. |
| Calipers or steel ruler; phone with slow-motion video | Measure travel, datum heights and head spacing. The servos do not report position, so record real motion against a ruler. |
| 8 lightweight rounded heads; 4-way stretch fabric | Optional: smooth plastic caps or panels, a removable fabric frame, and a way to fasten fabric to each head for the fastened variant (e.g., small clips). Start with no skin. |

### Budget

Indicative US parts budget: actuators about $70–95 for ten, assembled controller about $55, supply and cables about $25–45, mounting and optional fabric about $15–30. Allow roughly $165–225 before tax and shipping. Vendor prices and stock change; verify at purchase. [2–3]

Note: the board is selected for convenient assembled headers and its servo power input, not because the prototype requires 24 channels. A laptop is sufficient.

## 4. Wiring and first power-up

The controller needs logic power and the servos need motor power. USB powers the controller logic; the separate 5 V adapter powers the servo rail. A servo signal controls the desired position; it is not the power source. Never power eight servos through USB. [5–6]

| Connection | Destination |
| --- | --- |
| Computer USB | Maestro mini-B USB (data + logic power). |
| DC adapter positive (+5 V) | Maestro servo power terminal + (VSRV), through appropriate fused/rated harness if used. |
| DC adapter negative (0 V) | Maestro servo power terminal − (GND). Board already shares servo and logic ground. |
| Servo connector, each channel | Signal: usually orange/yellow. +: red. −: brown/black. Confirm actual colors and board labels. |
| VSRV=VIN jumper | Leave disconnected for USB-powered logic and separate motor supply. Do not wire VIN in this configuration. |

### Why this supply?

Pololu measured the FS90's stall current at about 0.6 A at 6 V, and about 200 mA running without load (its own test values, not a guaranteed specification at 5 V). Eight stalled servos total 4.8 A. A regulated 5 V / 6 A adapter is a reasonable prototype starting point, not a measured load result. Pololu support reports about 6 A for the servo rail traces; do not exceed that, and avoid stalled servos. [4, 10]

### What a disconnect does

In this wiring, USB powers the Maestro's logic, so unplugging USB stops all pulses and the servos go limp. The riskier case is the control program crashing or hanging while USB stays connected: the Maestro keeps the last target indefinitely. The Maestro's serial timeout handles that case (§5). Neither replaces the physical DC disconnect.

### Safe connection order

- With USB and adapter disconnected, secure the board and verify polarity and voltage of the unloaded adapter using the multimeter in DC voltage mode. Never put a meter in current mode across a supply.
- Connect the correctly rated DC harness to + and −; ensure no exposed stray strands or shorts. Connect only the first servo to channel 0, checking connector orientation.
- Connect USB, configure the board, and only then energize the servo supply while keeping the mechanism free of obstructions. Keep the mains adapter intact and unplug both supplies before rewiring.
- Keep a physical DC disconnect accessible. If anything jams, buzzes continuously, heats unusually or smells burnt, cut power immediately. Keep fingers, pets, and loose objects away.

## 5. One actuator, then eight

### A. Establish safe travel on channel 0

Install Pololu Maestro Control Center on Windows, complete initial setup and confirm firmware version 1.03 or later. The Mac does not depend on this GUI. [13] Configure the following settings, then verify that they persist. [7–9, 17]

- USB Dual Port serial mode.
- Servo channel mode.
- Startup/error behavior Off.
- CRC disabled, for the compact protocol.
- Conservative pulse limits around 1500 µs to begin with.
- Modest speed and acceleration.
- Serial timeout left at 0.00 (disabled) while calibrating with the GUI. If it fires mid-adjustment, the servos switch off.

Then establish travel:

- First test the bare servo with no rack or load. Command about 1500 µs to center it. Disconnect power; assemble the Kitronik mechanism according to its vendor instructions with rack centered and free to slide. [1]
- Energize; use the Status tab to command small steps around center, e.g. 1450–1550 µs only if mechanically safe. Observe direction and travel. Gradually increase range while avoiding any end stop or binding; back away from unsafe regions. If needed, expand the controller’s pulse limits in small increments, keeping generous safety margins.
- Measure positions in mm from a common datum, not from each actuator's own zero. Use the base surface or a fixed reference bar across all eight.
  - Measure the retracted and extended positions, plus one point near mid-travel to check that pulse-to-position is close to linear.
  - Approach each point from both directions and note any difference (gear backlash).
  - Record each calibrated endpoint in microseconds, with margin.
  - Do not infer travel from a nominal servo angle or assume every actuator is identical.

The GUI shows the generated/commanded pulse, not an independent measurement of the rack position. The FS90 has internal feedback but the standard three-wire unit does not report actual rack height to the computer.

### B. Install and calibrate all eight

- On a rigid base, mount all eight in a straight row with equal spacing and common extension direction. Leave clearance for motion, wires and the eventual heads; measure spacing rather than fixing it in code prematurely.
- Reconnect one at a time (power off for each wiring change); map left-to-right to channels 0–7. Repeat safe calibration for every actuator. Once the controller is configured, the Python jog tool (`python -m kinetic.jog`, Stage A2) can do this from either OS. It stays within the controller's min/max.

| Channel | Retracted µs | Extended µs | Retracted mm | Extended mm | Mid-travel check |
| --- | --- | --- | --- | --- | --- |
| 0 | measured | measured | from datum | from datum | mm at the mid pulse |
| 1–7 | measure individually | measure individually | measure individually | measure individually | measure individually |

Record direction in the endpoint pair: the extended pulse may be numerically smaller.

**Shared range:** the range all eight can reach is the overlap of their measured ranges: from the highest retracted height to the lowest extended height, in mm from the datum. Normalized height 0–1 maps onto this shared range, so a given height means the same millimetres on every head. Store the per-channel data, the channel map and the derived shared range in a committed file under `calibration/`. Keep the machine-local port in a file Git ignores.

**Controller-side limits:** after calibration, complete the controller setup:

1. Set each channel's min and max in Control Center to its calibrated endpoints, with margin, so the controller itself clamps any out-of-range target.
2. Set the serial timeout; start around 0.50 s.
3. Save the settings file from Control Center and commit it under `hardware/`. That file is the reference configuration for resets and for a replacement board.

Verify all eight with manual targets of 0, 0.5 and 1 before running a wave. Stop if any servo binds or supply voltage drops.

## 6. Hardware output and software verification

The Maestro accepts compact commands on its USB Command Port (not TTL Port). Use cross-platform Python + pySerial; list ports with `python -m serial.tools.list_ports -v`. In USB Dual Port mode, the serial baud argument does not set servo timing. [8–9, 13–15]

- **Windows** uses `COMx`; confirm the identified Command Port in Device Manager.
- **macOS** uses `/dev/cu.usbmodem<number>`; Pololu identifies the lower-numbered port of the pair as the Command Port.

Before moving anything, confirm the port is a Maestro: send Get Errors and expect a two-byte reply.

When switching computers, stop the program and close the port, switch off servo power with the mechanism in a safe state, and then move USB. Confirm the port and the same calibration before re-enabling motion. Never let the vendor GUI and our script control the device simultaneously.

The compact protocol commands this guide uses are below. Use only calibrated values on hardware. [9]

- **Set Target:** 0x84, the channel number, then the low and high seven bits of a target in quarter-microseconds. A target of zero turns pulses off.
- **Set Multiple Targets:** 0x9F, the number of targets, the first channel, then a low/high pair per target. It sets a contiguous block of channels in one command, so all eight take each frame's targets together. Mini Maestro only.
- **Get Errors:** 0xA1. Returns two bytes, low byte first, and clears the error register.

```python
import math

def quarter_us(pulse_us):
    if not math.isfinite(pulse_us):
        raise ValueError("Invalid pulse")
    q = round(pulse_us * 4)
    if not 0 <= q <= 0x3fff:
        raise ValueError("Pulse exceeds protocol range")
    return q

def packet(channel, pulse_us):
    if type(channel) is not int or not 0 <= channel < 8:
        raise ValueError("Prototype uses channels 0–7")
    q = quarter_us(pulse_us)
    return bytes([0x84, channel, q & 0x7f, (q >> 7) & 0x7f])

def multi_packet(first_channel, pulses_us):
    if (type(first_channel) is not int or not pulses_us
            or not 0 <= first_channel <= 8 - len(pulses_us)):
        raise ValueError("Prototype uses channels 0–7")
    out = bytearray([0x9F, len(pulses_us), first_channel])
    for us in pulses_us:
        q = quarter_us(us)
        out += bytes([q & 0x7f, (q >> 7) & 0x7f])
    return bytes(out)

assert packet(0, 1500) == bytes.fromhex("84 00 70 2e")
assert multi_packet(0, [1500, 1500]) == bytes.fromhex("9f 02 00 70 2e 70 2e")

SERIAL_TIMEOUT_ERROR = 1 << 5  # expected after any idle period once the timeout is set

def get_errors(port):
    port.reset_input_buffer()
    port.write(bytes([0xA1]))
    reply = port.read(2)
    if len(reply) != 2:
        raise RuntimeError("No reply to Get Errors: is this the Maestro Command Port?")
    return reply[0] | (reply[1] << 8)
```

Heights map to microseconds in two steps: first onto the shared mm range (§5), then through the channel's own calibration. Both steps use the `(1 - f) * a + f * b` form, so heights of exactly 0 and 1 land exactly on the endpoints:

```python
def height_to_mm(height, shared_lo_mm, shared_hi_mm):
    if not math.isfinite(height) or not 0 <= height <= 1:
        raise ValueError("Invalid height")
    return (1 - height) * shared_lo_mm + height * shared_hi_mm

def mm_to_us(mm, retracted_mm, extended_mm, retracted_us, extended_us):
    f = (mm - retracted_mm) / (extended_mm - retracted_mm)
    if not 0 <= f <= 1:
        raise ValueError("Target outside this channel's calibrated range")
    return (1 - f) * retracted_us + f * extended_us
```

Run the bench test only after single-channel GUI calibration, with channel 0 unloaded and mechanically clear. The script requires the Command Port and verified low, midpoint and high pulse values; it does not rely on default endpoints. It imports the functions above from `kinetic.maestro`, so both computers run identical source. It re-sends each target every 100 ms, which keeps the serial timeout from firing during the one-second holds.

```python
# kinetic/bench.py: run as  python -m kinetic.bench --port ... --low-us ... --center-us ... --high-us ...
# Run ONLY after GUI bring-up / calibration, unloaded and mechanically clear.
import argparse
import time

import serial

from kinetic.maestro import SERIAL_TIMEOUT_ERROR, get_errors, packet

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", required=True)
    parser.add_argument("--low-us", required=True, type=float)
    parser.add_argument("--center-us", required=True, type=float)
    parser.add_argument("--high-us", required=True, type=float)
    args = parser.parse_args()
    low, mid, high = args.low_us, args.center_us, args.high_us
    if not (0 < low < mid < high):
        parser.error("Use verified, ordered bench pulse limits")
    commands = [packet(0, us) for us in (mid, low, high, mid)]

    with serial.Serial(args.port, 115200, timeout=1, write_timeout=1) as s:
        errors = get_errors(s) & ~SERIAL_TIMEOUT_ERROR
        if errors:
            parser.exit(1, f"Maestro reported errors 0x{errors:04x}; investigate before moving.\n")
        try:
            for command in commands:
                hold_until = time.monotonic() + 1.0
                while time.monotonic() < hold_until:
                    s.write(command)
                    time.sleep(0.1)
        finally:
            # Best effort only; disabling pulses removes holding torque.
            s.write(packet(0, 0))

if __name__ == "__main__":
    main()
```

Use the appropriate virtual-environment Python interpreter to run `-m kinetic.bench --port <verified-port> --low-us <low> --center-us <center> --high-us <high>`. Replace all placeholders with actual calibrated values; only the port name and interpreter path differ between OSes. The examples have not been run on physical hardware. The final zero command is best-effort, not guaranteed if communication fails. It is not an emergency stop: removing pulses can release holding torque.

### Arming and stopping the hardware

| State | Meaning | Next |
| --- | --- | --- |
| Disconnected | Port closed. | Arm: open the port, confirm with Get Errors, then arm. |
| Arming | Enable channels one at a time, about 0.5 s apart to limit inrush, at the rest pose. Never enable two in one tick, even after a late tick. A channel that was Off can jump to its first target at full speed, ignoring the speed limits [9]. So choose a rest pose close to where the heads sit when limp, and keep the mechanism clear. | Armed, Stop. |
| Armed | All channels on, holding the rest pose until an explicit Play, even if the simulator is already playing. | Run, Stop. |
| Running | A limited frame is sent every tick. | Pause, Stop, error. |
| Paused | The animation phase is frozen and the limiter settles on the frozen frame. Keep re-sending the target every tick as the heartbeat for the serial timeout. | Run, Stop. |
| Stopped | Ramp to the rest pose through the limiter, then hold. Hold or Off depends on the real load; decide with the fabric fitted (§8). Until then, Disconnect switches everything Off. | Arm, Disconnect. |
| Off | A fault switched every channel Off at once, without a ramp. The fault stays reported until the next successful Arm. | Arm, Disconnect. |

Every tick sends one Get Errors, then one Set Multiple Targets. Any error switches every channel Off at once and goes to Off if the port still works, otherwise to Disconnected. Nothing moves again until an explicit Arm. Errors include a write failure, a lost reply, an invalid frame, a gap between sends long enough that the controller's serial timeout may have fired, any bit from Get Errors, and the animation loop itself stopping. A serial timeout left over from before the session is ignored when connecting. During a session it is a fault, because the controller has already switched the pulses Off and the next target would switch them on again at full speed. If the browser that armed the hardware disconnects, the server stops the hardware. If the program dies without reaching Stopped, the serial timeout switches the pulses Off. The physical DC disconnect remains the emergency stop.

### Frame rate on hardware

The Maestro's default servo pulse period is 20 ms. At 25 Hz each new target lasts two pulses, which can show as small visible steps. Compare 25 Hz and 50 Hz on the real row, using slow-motion video against a ruler, before settling the hardware rate.

### Offline and live validation

**Unit tests:** run every test on 1 × 1, 1 × 8, 8 × 8, 16 × 16 and non-square grids. Cover:

- Frame shape, length, row-major indexing, wavelength, direction and phase.
- Invalid values: NaN, out-of-range and mismatched lengths.
- Phase continuity when travel speed or wavelength changes mid-run.
- Motion limiter speed and acceleration bounds, and the first-frame ramp.
- Height → mm → µs mapping onto the shared range, including reversed endpoint pairs and heights of exactly 0 and 1.
- Exact Set Target and Set Multiple Targets bytes.
- Control messages: invalid ones get `error`, `set_grid` is refused while armed, and hardware messages are refused without `--hardware`.
- WebSocket connections with a foreign `Origin` are rejected.
- Arm/stop state transitions.
- With FakeSerial recording commands, non-1 × 8 frames cause zero writes.

**Browser:** run the simulator for several cycles at multiple grid sizes on both computers. Verify dimension changes, frame delivery and the fabric view.

**Live:** select the 1 × 8 layout, reduce amplitude, run slowly and send only calibrated positions. Stop safely on errors or disconnect.

**Watchdog check:** with the row running at low amplitude, kill the Python process. Pulses should switch off within the serial timeout.

## 7. Surface experiment and completion

Once the exposed heads move reliably, compare surface treatments. None requires another motor or an independently commanded tilt axis.

### Option A: flexible membrane (recommended first)

Fit smooth, rounded, lightweight heads to the racks. Stretch a thin four-way stretch fabric (e.g., spandex/Lycra) lightly over the row on a removable frame.

A tensioned fabric resting on the heads can only be pushed up, never pulled down. Anchored only at the row ends, it runs straight from one raised head to the next and skips lower heads in between, so a wave turns into a tent over the peaks. Valleys appear only if something pulls the fabric down. Compare three variants, first in the simulator's fabric view (§2), then on the row:

1. Resting, anchored at the row ends. This is the baseline; expect it to lose the valleys.
2. Resting, anchored along both long sides below the heads, so tension pulls the fabric down between heads.
3. Fastened to each head. The fabric then follows the heads both ways, but its tension also pulls on every servo, in both directions.

Start with very low tension and small amplitude; compare neutral and side lighting. Fabric tension is a constant load on the servos; FS90 stall torque is about 1.3 kg·cm at 4.8 V [4]. Watch for buzz and heat while holding. Increase tension only if the motion remains free.

### Option B: linked, passively tilting plates

Use lightweight plates attached by a compliant pivot or small ball joint. Elastic links between edges may tilt plates when adjacent heights differ. This is an experiment, not a guaranteed angle or motion: tension may also create side load, rotation, binding or excessive servo load. A guided head may be needed. Stop if movement degrades. A membrane is simpler to validate first.

### Acceptance criteria

- **Simulator:** configurable positive row/column dimensions, manual control of any pixel, a stable wave animation and a fabric view of the three Option A variants. Check these in 1 × 8, 8 × 8, 16 × 16 and non-square layouts; they are test examples, not fixed presets. Both outputs share the Frame contract and the motion limiter, and the hardware accepts only 1 × 8.
- **Cross-platform:** automated tests pass in CI on macOS and Windows, and the server/browser simulator launches on both actual computers. After one-time setup on Windows, verify port discovery, single-channel motion and a 1 × 8 animation from each OS. Switching machines requires no source changes.
- **Hardware:** all eight move independently within the shared calibrated range. Several short wave cycles repeat with no binding, brownouts, sustained buzz or abnormal heating. Killing the program stops the pulses within the serial timeout. Keep a reachable DC disconnect.
- **Visual:** record the exposed heads and each fabric variant under directional light, with a ruler in frame. Compare smoothness, perceived relief, mechanical response, and simulated against real motion. Confirm safe rest/stop with the actual load before applying tension.

The prototype is complete when the configurable simulator runs on Mac and Windows, eight physical pixels animate reliably, and both modes use the same animation engine. The surface experiment is optional; larger physical arrays, camera interaction and independent tilt are deliberately deferred.

## 8. Open decisions

| Decision | Why it matters | Until decided |
| --- | --- | --- |
| Wall-mounted or tabletop | It changes the load direction on the acrylic racks, fabric sag, lighting, the rest pose and what happens when servos go limp. | Bench tests run tabletop with actuators pointing up. |
| Stage B alongside Stage A | B needs only the parts and the Windows PC; running it early surfaces mechanical problems sooner. | Proposed: start B when the parts arrive. |
| Fabric holding method | The resting fabric may lose valleys (§7). | Decided by the Option A experiment. |
| Stop behavior: hold or Off | It depends on the real load, especially fabric tension (§6). | Hold during bench tests. |
| Hardware frame rate | 25 Hz may show visible steps (§6). | 25 Hz until compared with 50 Hz on the row. |
| Python and Node.js versions | They must match on both machines and in CI. | Decided in M1: Python 3.13 and Node.js 26 LTS. |

## References and practical resources

Vendor documentation and prices checked December 2026. Follow the actual kit revision, board markings and current vendor specifications at assembly time. These links support the proposed components and interfaces; they do not represent a physical test of this prototype.

- 1. [Kitronik 2595 Linear Actuator Kit](https://kitronik.co.uk/products/2595-linear-actuator)
- 2. [RobotShop: Kitronik Linear Actuator Micro Servo Kit](https://www.robotshop.com/products/kitronik-linear-actuator-micro-servo-kit)
- 3. [Pololu Mini Maestro 24, model 1356](https://www.pololu.com/product/1356)
- 4. [Pololu: FS90 micro servo specifications](https://www.pololu.com/product/2818/specs)
- 5. [Maestro user guide: wiring and power](https://www.pololu.com/docs/0J40/7.a)
- 6. [Maestro user guide: pinout](https://www.pololu.com/docs/0J40/1.b)
- 7. [Maestro user guide: software and configuration](https://www.pololu.com/docs/0J40/3)
- 8. [Maestro user guide: serial interface](https://www.pololu.com/docs/0J40/5.a)
- 9. [Maestro user guide: serial servo commands](https://www.pololu.com/docs/0J40/5.e)
- 10. [Pololu support: servo power rail current](https://forum.pololu.com/t/mini-maestro-servo-controller-max-current/20233)
- 11. [Three.js documentation: Mesh](https://threejs.org/docs/pages/Mesh.html)
- 12. [MIT Tangible Media Group: inFORM](https://tangible.media.mit.edu/project/inform/)
- 13. [Pololu Maestro: Supported Operating Systems](https://www.pololu.com/docs/0J40/1.d)
- 14. [pySerial: supported platforms](https://pyserial.readthedocs.io/en/latest/pyserial.html)
- 15. [pySerial: serial port discovery](https://pyserial.readthedocs.io/en/stable/tools.html)
- 16. [Python: virtual environments](https://docs.python.org/3/library/venv.html)
- 17. [Maestro user guide: errors and serial timeout](https://www.pololu.com/docs/0J40/4.e)
