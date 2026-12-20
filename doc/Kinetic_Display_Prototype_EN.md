# Programmable Kinetic Display

Configurable 2D simulator + eight-actuator physical prototype · Development guide · December 2026

## 1. Project background and design goal

The project began with interactive mechanical mirrors: a camera observes a visitor and a physical grid changes its surface to form a silhouette. Instead of reproducing a flip-dot mirror, the goal is an original kinetic home-art object with a surface that physically rises and falls. Traveling waves, ripples, shifting highlights and sculptural relief are the first visual effects to explore.

A fully articulated pixel could translate and tilt independently, but multiple motors and joints would greatly increase mechanical complexity. The first prototype uses one linear actuator per pixel. Relative heights can later create apparent or passive tilt through a stretchable surface; active pitch and roll are not required.

### Prototype boundaries

- **Physical prototype:** Eight independently commanded actuators in a single straight row (1 × 8), approximately 20 mm nominal travel per Kitronik unit. Actual usable travel must be measured; it may be less. [1–2]
- Start with manual control and repeatable wave animations, then optionally test a smooth flexible membrane over rounded pixel heads.
- Prioritize visual quality and a satisfying demonstration over noise or long-duty-cycle operation. Run only short, supervised tests.
- **Software simulator:** Configurable two-dimensional grid from day one. Default to 1 × 8 to match the physical prototype, but also support 8 × 8, 16 × 16 and other practical dimensions. It is not an eight-actuator-only tool.
- No camera, person segmentation, independent tilt, final enclosure, custom PCB, or larger **physical** array in this phase. No Raspberry Pi is necessary.

### Cross-platform development and debugging (required)

All project-owned software must run natively on both macOS and Windows: the animation engine, browser simulator, tests, local server and USB serial driver. Use the Mac primarily for development and the Windows PC for hardware debugging, while keeping the ability to run the same workflow on either machine. No OS-specific fork of the source code, WSL, VM or Raspberry Pi is required.

| Capability | macOS | Windows |
| --- | --- | --- |
| Python engine, server, automated tests | Native Python + same dependencies | Native Python + same dependencies |
| Three.js simulator | Modern browser + Node.js | Modern browser + Node.js |
| USB control of configured Maestro | pySerial, USB Command Port | pySerial, USB Command Port |
| Initial Maestro configuration, firmware and vendor GUI | No native Pololu Control Center | Perform on Windows with Pololu Control Center |

Pololu supports Mac USB virtual serial ports after the controller is configured on Windows or Linux. For macOS 10.11 or later the board needs firmware 1.03 or later. Use Windows for this one-time setup, including firmware verification; settings are stored on the controller. Verify USB communication on both of the actual computers after delivery. [13–15]

**Shared repository:** Use Git for source, tests, calibration data and dependency manifests. Pin the same Python and Node.js versions in project documentation. Commit Python dependency definitions and the frontend lockfile; rebuild local environments per machine. Use `pathlib` for paths, UTF-8 for data files, and Python entry points rather than OS-specific shell scripts. Keep virtual environments, generated files and machine-local serial port settings out of Git. Do not copy `.venv` or `node_modules` across operating systems.

Once the project scaffold and its `requirements.txt` exist, run these commands from the repository root:

**macOS (Terminal):**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest
.venv/bin/python -m serial.tools.list_ports
```

**Windows (PowerShell):**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m serial.tools.list_ports
```

Use the selected Python 3 version on each machine. The requirements should include the chosen server stack, pySerial and pytest or an equivalent test framework. In the frontend directory, once the Vite scaffold and lockfile exist, run `npm ci` and `npm run dev` on either OS (use `npm.cmd` if PowerShell blocks npm's script shim). The same browser URL and WebSocket protocol apply on both. These are planned project commands, not an existing repository.

For the hardware driver, discover the serial device at runtime and accept an explicit `--port` argument. Calibration belongs to the actuator/board, not the computer; store it separately from the machine-specific port identifier. Never automatically choose the first serial port and start moving hardware.

### Development sequence

| Stage | Deliverable |
| --- | --- |
| A · Software first | Cross-platform browser 3D simulator with configurable 2D grids, repeatable waves, manual controls and optional skin visualization. |
| B · One real actuator | Assemble, wire, and calibrate channel 0 using the controller GUI. |
| C · Eight real actuators | Mount eight units; select the 1 × 8 layout and use the shared Frame interface to connect hardware. |
| D · Surface experiment | Compare exposed pixel heads with a lightly tensioned stretch fabric. |

Proceed to the next stage only after the current stage works independently. This guide is a proposed build plan, not a tested hardware design.

## 2. Software first: browser simulator

Build a lightweight virtual prototype while waiting for parts. Use Three.js for a browser view and a small Python process for the animation engine and future USB driver. The simulator is a visualization of target positions, not a physics simulation or a claim about actual actuator performance. [11]

### Shared output contract

| Layer | Responsibility |
| --- | --- |
| Animation engine | Produces a Frame for the configured grid, initially at 25 Hz (40 ms step), with each pixel a finite height in [0, 1]. |
| Simulator output | Publish the frame as JSON over local WebSocket. Browser constructs the grid from its dimensions, maps heights to virtual vertical positions and renders at display refresh rate. |
| Hardware output | Accept only 1 × 8 frames; map heights via eight per-channel calibrations to µs and encode Maestro serial commands. |

Use a monotonic clock for elapsed seconds, not frame count or wall clock. The engine should know neither Three.js nor the controller. A JSON frame can be as simple as:

```json
{"t": 0.0, "rows": 1, "cols": 8, "heights": [0.5, 0.85, 1, 0.85, 0.5, 0.15, 0, 0.15]}
```

`Frame` is a grid of desired normalized extension heights, not a servo command. `rows` and `cols` are positive integers; `heights` contains exactly `rows * cols` finite numbers in [0, 1]. Row-major index is `row * cols + col` (zero-based). `t` is elapsed time in seconds. Validate dimensions, length and all values before delivering a frame. The browser may choose any practical grid size; resource limits protect against accidentally allocating an enormous array. The physical output rejects every layout except 1 × 8 before sending any commands, rather than truncating a larger grid.

### First animation

Default to one sinusoidal spatial period across columns and a four-second time cycle. Configurable row/column phase terms allow horizontal, vertical or diagonal traveling waves across any grid size. Reduce amplitude or increase period during initial physical tests.

```python
import math

def wave_frame(t, rows, cols, period=4.0, cycles_x=1.0, cycles_y=0.0):
    if type(rows) is not int or type(cols) is not int or min(rows, cols) < 1:
        raise ValueError("Grid dimensions must be positive integers")
    if not all(map(math.isfinite, (t, period, cycles_x, cycles_y))) or period <= 0:
        raise ValueError("Invalid wave parameters")
    heights = [
        0.5 + 0.5 * math.sin(
            2 * math.pi * (cycles_x * col / cols + cycles_y * row / rows - t / period)
        )
        for row in range(rows)
        for col in range(cols)
    ]
    return {"t": t, "rows": rows, "cols": cols, "heights": heights}
```

### Implementation starting point

Suggested layout: engine.py for wave math, clock and Frame; outputs.py for the output interface and test recorder; server.py to publish frames on a local WebSocket; web/ for the browser renderer; maestro.py for the future serial output.

Suggested stack: Python 3 + FastAPI/Uvicorn (WebSocket service), Vite + TypeScript + Three.js in the browser. On connect, consume the latest frame; indicate disconnection and resume on reconnect. Bind the development server to localhost.

Implement `wave_frame` and unit tests first, then the local WebSocket and a configuration-driven 3D grid. Rebuild virtual instances when dimensions change. Add side lighting, manual controls, 2D fabric interpolation and additional effects last.

### Browser features

- Movable heads and stems based on grid dimensions; controls for rows, columns, pitch and maximum travel (20 mm nominal until measured). Orbit camera, directional lighting and side view.
- Play/pause, speed and amplitude, manual per-pixel height control, numeric targets and optional interpolated skin (curve for one row, mesh for multiple rows). Use smoothing for visual presentation only, not to hide invalid frames.
- Simulator-only by default, with no automatic connection to hardware. Permit changing dimensions at runtime in simulation; if hardware output is enabled, disable changing dimensions until hardware is safely stopped and disconnected.
- For larger grids consider Three.js InstancedMesh or equivalent batched rendering. Set a resource-protection limit while allowing configurable sizes; benchmark achievable frame rates on both machines.

Keep rendering and engine separate. A fake output can record frames of any size for tests. The physical driver consumes the same Frame only when a 1 × 8 layout is selected, without changing the animation math.

## 3. Hardware and shopping list

The Kitronik kit already converts rotational servo motion into linear motion through a rack and pinion. The Pololu Mini Maestro is a ready-made USB servo controller: the computer sends position commands, the board generates timing signals, and the servo drives its internal position-control loop. No custom electronics design is needed. [1, 3–4]

| Part / quantity | Purpose and purchasing notes |
| --- | --- |
| 8 × Kitronik 2595 kit | Includes FS90 servo and acrylic linkage. Prefer identical units. [1–2] |
| 1 × Pololu Mini Maestro 24, #1356 (assembled) | USB-controlled servo outputs; plug-in headers and servo power terminal. Use channels 0–7 only. [3] |
| 1 × USB mini-B data cable | Mini-B at board; USB-A or USB-C at computer as appropriate. |
| 1 × regulated 5 V DC, 6 A adapter | Reputable enclosed, safety-certified supply; compatible rated DC connector/harness; no exposed mains. Consider 5 A inline DC fuse on positive lead. |
| Base, fasteners, standoffs | Rigid nonconductive board, screws, brackets, ruler, screwdriver. Secure controller and actuators. |
| Multimeter; rated DC leads | Verify supply voltage and polarity before connecting. Use cables/terminals rated for the intended current. |
| 8 lightweight rounded heads; 4-way stretch fabric | Optional; smooth plastic caps or panels, removable fabric clamp/frame. Start with no skin. |

### Budget

Indicative US parts budget: actuators about $55–75 for eight, assembled controller about $55, supply and cables about $25–45, mounting and optional fabric about $15–30. Allow roughly $150–205 before tax and shipping. Vendor prices and stock change; verify at purchase. [2–3]

Note: the board is selected for convenient assembled headers and its screw-terminal servo supply, not because the prototype requires 24 channels. A laptop is sufficient.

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

Pololu measured FS90 stall current at 6 V at about 0.6 A (not a guaranteed specification at 5 V). Eight such readings total 4.8 A. A regulated 5 V / 6 A adapter is a reasonable prototype starting point, not a measured load result. Pololu support reports about 6 A for the servo rail traces; do not exceed that, and avoid stalled servos. [4, 10]

### Safe connection order

- With USB and adapter disconnected, secure the board and verify polarity and voltage of the unloaded adapter using the multimeter in DC voltage mode. Never put a meter in current mode across a supply.
- Connect the correctly rated DC harness to + and −; ensure no exposed stray strands or shorts. Connect only the first servo to channel 0, checking connector orientation.
- Connect USB, configure the board, and only then energize the servo supply while keeping the mechanism free of obstructions. Keep the mains adapter intact and unplug both supplies before rewiring.
- Keep a physical DC disconnect accessible. If anything jams, buzzes continuously, heats unusually or smells burnt, cut power immediately. Keep fingers, pets, and loose objects away.

## 5. One actuator, then eight

### A. Establish safe travel on channel 0

Install Pololu Maestro Control Center on Windows, complete initial setup and confirm firmware version 1.03 or later. The Mac does not depend on this GUI. [13] In the settings, select USB Dual Port, servo channel mode, startup/home behavior Off, disable CRC for the compact sample protocol, and initially use conservative pulse limits around 1500 µs. Configure a modest speed and acceleration; verify the persisted settings. [7–9]

- First test the bare servo with no rack or load. Command about 1500 µs to center it. Disconnect power; assemble the Kitronik mechanism according to its vendor instructions with rack centered and free to slide. [1]
- Energize; use the Status tab to command small steps around center, e.g. 1450–1550 µs only if mechanically safe. Observe direction and travel. Gradually increase range while avoiding any end stop or binding; back away from unsafe regions. If needed, expand the controller’s pulse limits in small increments, keeping generous safety margins.
- Measure retracted and extended positions in mm. Record each calibrated endpoint in microseconds, with margin. Do not infer travel from a nominal servo angle or assume every actuator is identical.

The GUI shows the generated/commanded pulse, not an independent measurement of the rack position. The FS90 has internal feedback but the standard three-wire unit does not report actual rack height to the computer.

### B. Install and calibrate all eight

- On a rigid base, mount all eight in a straight row with equal spacing and common extension direction. Leave clearance for motion, wires and the eventual heads; measure spacing rather than fixing it in code prematurely.
- Reconnect one at a time (power off for each wiring change); map left-to-right to channels 0–7. Repeat safe calibration for every actuator.

| Channel | Retracted pulse | Extended pulse | Safe travel |
| --- | --- | --- | --- |
| 0 | measured µs | measured µs | measured mm |
| 1–7 | measure individually | measure individually | measure individually |

Record direction in the endpoint pair: the extended pulse may be numerically smaller. Verify all eight with manual targets of 0, 0.5 and 1 before running a wave. Stop if any servo binds or supply voltage drops.

## 6. Hardware output and software verification

The Maestro accepts compact commands on its USB Command Port (not TTL Port). Use cross-platform Python + pySerial; list ports with `python -m serial.tools.list_ports`. Windows uses `COMx`; confirm the identified Command Port in Device Manager. macOS uses `/dev/cu.usbmodem<number>`; Pololu identifies the lower-numbered port of the pair as the Command Port. In USB Dual Port mode, the serial baud argument does not set servo timing. [8–9, 13–15]

When switching computers, stop the program and close the port, switch off servo power with the mechanism in a safe state, and then move USB. Confirm the port and the same calibration before re-enabling motion. Never let the vendor GUI and our script control the device simultaneously.

A Set Target command contains 0x84, the channel number, and the low/high seven bits of a target in quarter-microseconds. A target of zero turns pulses off. Use only calibrated values on hardware.

```python
import math

def packet(channel, pulse_us):
    if type(channel) is not int or not 0 <= channel < 8:
        raise ValueError("Prototype uses channels 0–7")
    if not math.isfinite(pulse_us):
        raise ValueError("Invalid pulse")
    q = round(pulse_us * 4)
    if not 0 <= q <= 0x3fff:
        raise ValueError("Pulse exceeds protocol range")
    return bytes([0x84, channel, q & 0x7f, (q >> 7) & 0x7f])

assert packet(0, 1500) == bytes.fromhex("84 00 70 2e")

def target_us(height, retracted_us, extended_us):
    if not math.isfinite(height) or not 0 <= height <= 1:
        raise ValueError("Invalid height")
    return retracted_us + height * (extended_us - retracted_us)
```

Run the following only after single-channel GUI calibration, with channel 0 unloaded and mechanically clear. The script requires the Command Port and verified low, midpoint and high pulse values; it does not rely on default endpoints. Include the packet function above in the same `bench.py`. Both computers use identical Python source.

```python
# bench.py: include packet() above, including its math import.
# Run ONLY after GUI bring-up / calibration, unloaded and mechanically clear.
import argparse
import serial
import time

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
        try:
            for command in commands:
                s.write(command)
                time.sleep(1)
        finally:
            # Best effort only; disabling pulses removes holding torque.
            s.write(packet(0, 0))

if __name__ == "__main__":
    main()
```

Use the appropriate virtual-environment Python interpreter to run `bench.py --port <verified-port> --low-us <low> --center-us <center> --high-us <high>` (replace all placeholders with actual calibrated values; only the port name and interpreter path differ between OSes). The examples have not been run on physical hardware. The final zero command is best-effort, not guaranteed if communication fails. It is not an emergency stop: removing pulses can release holding torque.

### Offline and live validation

- Unit-test 1 × 1, 1 × 8, 8 × 8, 16 × 16 and non-square grids; verify shape, length, row-major indexing, period, phase, invalid values (NaN/out-of-range/mismatched lengths), reversed endpoint pairs and exact packet bytes. Use FakeSerial to record commands and ensure that non-1 × 8 frames cause zero writes.
- Run the browser for several cycles at multiple grid sizes on both computers; verify dimension changes, frame delivery and skin preview. Validate every target. Select the 1 × 8 layout for hardware, reduce amplitude, run slowly and send only calibrated positions; stop safely on errors or disconnect.

When first enabling an inactive servo, do not rely on controller speed limits to prevent sudden motion; keep the mechanism mechanically clear.

Software pause should hold a safe target, and stop behavior must be chosen for the real mechanical load. The physical power disconnect is the fallback. Avoid assuming a USB disconnect stops motion.

## 7. Surface experiment and completion

Once the exposed heads move reliably, compare two surface treatments. Neither requires another motor or an independently commanded tilt axis.

### Option A: flexible membrane (recommended first)

Fit smooth, rounded, lightweight heads to the racks. Stretch a thin four-way stretch fabric (e.g., spandex/Lycra) lightly over the row, anchoring the edges to a removable frame. Raise neighboring heads at different heights: the fabric follows the profile, creating slopes and more continuous light and shadow. Start with very low tension and small amplitude; compare neutral and side lighting. Increase only if the motion remains free.

### Option B: linked, passively tilting plates

Use lightweight plates attached by a compliant pivot or small ball joint. Elastic links between edges may tilt plates when adjacent heights differ. This is an experiment, not a guaranteed angle or motion: tension may also create side load, rotation, binding or excessive servo load. A guided head may be needed. Stop if movement degrades. A membrane is simpler to validate first.

### Acceptance criteria

- Simulator: configurable positive row/column dimensions, manual control of any pixel, stable wave animation and approximate skin view in 1 × 8, 8 × 8, 16 × 16 and non-square layouts. Both outputs share the Frame contract; hardware only accepts 1 × 8. These are test examples, not fixed presets.
- Cross-platform: pass automated tests and launch the server/browser simulator on both actual computers. After one-time setup on Windows, verify port discovery, single-channel motion and a 1 × 8 animation from each OS. Switching machines requires no source changes.
- Hardware: all eight move independently within measured limits; repeat several short wave cycles with no binding, brownouts, sustained buzz or abnormal heating. Keep a reachable DC disconnect.
- Visual: record exposed heads and the optional fabric under directional light; compare smoothness, perceived relief and mechanical response. Confirm safe rest/stop with the actual load before applying tension.

The prototype is complete when the configurable simulator runs on Mac and Windows, eight physical pixels animate reliably, and both modes use the same animation engine. The surface experiment is optional; larger physical arrays, camera interaction and independent tilt are deliberately deferred.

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
