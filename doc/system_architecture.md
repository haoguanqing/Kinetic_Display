# How the kinetic mirror fits together

**Proposal for review.** Design around a removable 4 × 4 tile with one controller and two groups of eight servo connections. Test one group first, starting with one servo. Keep the number of motors sharing each power supply open until we know the load. The [hardware handoff](hardware_handoff.md) has the mechanical sketch, reference parts and historical prices.

## What goes where

~~~text
Front view                       Signal path for the proposed wall

       camera                    Camera → local computer → powered USB hub
    ┌─────┬─────┐                                            │
    │ T1  │ T2  │                One USB connection per tile ─┤ × 6
    ├─────┼─────┤                                            │
    │ T3  │ T4  │                Inside one tile              ▼
    ├─────┼─────┤                                  Mini Maestro 24
    │ T5  │ T6  │                                   ├─ 0–7   → A → top two rows
    └─────┴─────┘                                   └─ 8–15  → B → bottom two rows
~~~

- **Computer.** Run camera segmentation locally, or select a programmed effect. The engine and motion limiter produce one frame of 12 rows × 8 columns. A future hardware output would split that frame by tile, apply each pixel's measured calibration and send 16 positions to each controller. The current [prototype](Kinetic_Display_Prototype_EN_revised.md) drives only a 1 × 8 row.
- **Frame.** Keep the camera, lamp, removable skin, hub and cable routes on the frame. Budget lighting separately. Each 240 × 240 mm tile keeps the 60 mm spacing across seams. The 480 × 720 mm face excludes trim. The extended head already reaches 96 mm in the sketch. Mock up ventilated compartments along the two outer edges for each tile's controller, converters and distribution boards. A compartment of width `w` on each side makes the total width `480 mm + 2w` before trim. Check lead lengths, bend space and access with a cardboard model.
- **Tile.** Give each tile a labeled USB lead and keyed low-voltage power inlet. Number from the viewer's side. For example, T4 is the middle right tile. Its top left pixel is global row 4, column 4 (zero-based), channel 0, socket A1. Label both ends and keep calibration with the physical actuator. With all power disconnected, check that a center actuator can come out without disturbing the next tile.
- **Controller.** The USB-powered Maestro generates the timed pulses that tell each servo where to turn. Each pixel gets one signal. Using six controllers keeps wiring local and reuses the row controller design. It costs more than a microcontroller per tile. Verify timing across USB devices before buying six. Map each tile explicitly to a device and port. Never pick the first available port.

## Two paths meet at each servo

The distribution board combines a position signal, motor supply and ground at each three-pin socket. Ground gives the signal a common voltage reference. The motor current needs its own rated supply and return wires.

~~~text
Bench, one group

PC → USB → Maestro ── individual signals + ground ───────────┐
                                                           ▼
Regulated 5 V source → protection → DC cutoff → distribution A → SG90s

Proposed tile, replacing the bench supply

External enclosed 24 V adapter → protected feed → DC cutoff
    ├─ protected A → step down to 5 V → protected output A → distribution A
    └─ protected B → step down to 5 V → protected output B → distribution B
~~~

Each power arrow includes a return conductor. These are block diagrams. Protection, wire, connectors and disconnect ratings still need review.

1. **Bench.** Confirm the actual servo accepts 5 V. Use a regulated, current-limited source with a reachable physical cutoff. Start with one unloaded servo. A single distribution board and its signal harness can move to the tile later.
2. **Tile.** A step-down converter reduces voltage near the motors so the longer feed carries less current. **24 V goes only to converter inputs.** The [candidate converter](https://www.gobilda.com/6a-bec-voltage-regulator-5-30v-input-3-3v-5v-6v-8-4v-12v-output-screw-terminals/) defaults to 3.3 V. Set the jumper with power disconnected. Verify polarity and output voltage with servos unplugged before connecting them. Use physically different connectors for 24 V and 5 V.
3. **Both layouts.** Follow [Pololu's external power guidance](https://forum.pololu.com/t/maestro-mini-12-powering-servos-from-different-sources/6772/2). Run only signals and ground from the Maestro. Leave its servo positive pins, VIN and VSRV=VIN jumper disconnected. The [distribution board](https://www.gobilda.com/servo-power-distribution-board-8-channel/) passes input voltage straight through and joins all its positive pins. Keep A and B positives separate, insulate unused pass-throughs and disable signal sharing. Splitting a group across two converters requires separate positive rails, for example two boards.
4. **Wall.** Use one external adapter for the first tile. Later compare independent adapters against a shared 24 V supply with six individually protected feeds. Require a reachable means to cut motor power to the entire display. Keep mains inside certified enclosed equipment. Review shared grounds, USB return paths, short-circuit protection, cooling and mounting with an experienced builder before scaling.

## What size supply?

Use the current drawn **at the same time** by a whole group. Holding the fabric determines sustained demand. Starts and reversals can cause short voltage dips. A blocked motor is a separate fault case. [Pololu explains servo current](https://www.pololu.com/blog/16/electrical-characteristics-of-servos-and-introduction-to-the-servo-control-interface).

For two equally loaded groups, assume 5 V at the servos and 90% converter efficiency. These are calculation examples, with no reserve, wiring losses, lighting or computer power included.

| Example current per group | Tile output, 5 V | Tile input, 24 V | Six tiles, 24 V | Converter heat per tile |
| ---: | ---: | ---: | ---: | ---: |
| 2 A | 20 W | 0.93 A | 5.56 A | 2.2 W |
| 4 A | 40 W | 1.85 A | 11.11 A | 4.4 W |
| 6 A | 60 W | 2.78 A | 16.67 A | 6.7 W |

For example, two 4 A groups need 8 A at 5 V. The 24 V feed carries about `40 W ÷ 0.90 ÷ 24 V = 1.85 A`. The short output leads still carry 4 A each. A 0.05 Ω round trip on a 4 A lead would lose 0.20 V before the servo. Measure at the farthest plug.

The [90 W adapter](https://www.meanwell.com/Upload/PDF/GST90A/GST90A-SPEC.PDF) is a candidate for one tile. **The 6 A row is a boundary calculation.** The converter maker calls for combined draw below 6 A and accounting for stalls. Eight hypothetical loads of 0.75 A already reach that limit. Obtain credible fault-current data for the actual batch or design a current limit with verified shutdown behavior. Split the group or change converters if needed.

## How to decide whether to add motors

| Check | Decision |
| --- | --- |
| One bare servo, then guided head, then skin | Record supply voltage, holding current, start and reversal peaks with duration, temperature and sag. Check both a raised pixel and a valley. Never deliberately stall the servo. |
| Add motors only within the verified supply and wiring limits | Repeat with synchronized reversals and a stationary pose during a short supervised test. Capture brief dips at the farthest plug and peaks at the group supply. A slow meter can miss both. Stop on binding, persistent buzzing, abnormal heating, resets or unstable voltage. |
| One complete tile | Measure both groups together, 24 V startup, converter temperatures and cable losses in the proposed enclosure. Verify ratings with margin and at operating temperature. Check DC fuse curves, inrush, interrupt ratings and whether source current limiting prevents a fuse from clearing. A branch fuse may miss one jammed servo. |
| Stop, fault and restart | Configure [startup/error Off](https://www.pololu.com/docs/0J40/4.b) and a [serial timeout](https://www.pololu.com/docs/0J40/4.e). On a missing tile, stop sending motion and switch reachable channels off. Test lost communication and power recovery. A USB-powered controller can retain targets across a motor power cut. Inhibit restart until outputs are off and the operator explicitly re-arms. Verify this interlock before wall use. |

Use a physical motor cutoff for a jam. Stopping pulses leaves the supply energized. Disconnect motor and USB power before changing wiring. Check how the skin and heads settle without power.
