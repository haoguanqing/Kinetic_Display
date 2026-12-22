# Hardware handoff · Programmable Kinetic Display

## Pick up here

**Simplify power and wiring before designing parts.** Start with [one SG90 on the bench](#one-servo-on-the-bench) if a Maestro is available. For a 16-servo tile, [two Matek boards](#lower-cost-power-for-one-tile) bring the power estimate to **$109–124** at the lowest advertised prices. Compare that with a single USB controller that can also distribute motor power. The [system architecture](system_architecture.md) describes the original separate-board approach and load tests.

Our first mechanical candidate is a roughly $1 positional SG90 driving a guided Scotch yoke. No purchase, physical test or measured result for our SG90 batch is recorded here.

The owner is comfortable with software and new to electrical engineering. Explain hardware choices from first principles, including what to buy, how parts connect, what can go wrong and what to measure. The priority is proving the physical display can work at a reasonable cost. Keep the [prototype guide](Kinetic_Display_Prototype_EN_revised.md) and [software plan](implementation_plan.md) unchanged during this exploration.

The [project brief](project_brief.md) describes the goal. A camera sees someone raise an arm and the living room wall sculpture slowly takes on their pose. Person segmentation must run locally. Test the silhouette in simulation before committing to a full panel. The [brainstorm](brainstorm.md) covers camera processing, manually positioned pegs, surface treatments, lighting and other actuator technologies.

**The defining mechanical test** is whether one head can move to an intermediate height, hold it under a light skin and return repeatably while its neighbors stay put. A mechanism that continually cycles or moves a whole row loses independent control of the silhouette.

## What one pixel has to fit

| Working assumption | Why it matters |
| --- | --- |
| 8 columns × 12 rows, 96 pixels | Preferred portrait experiment. Use `rows=12, cols=8` in software. Keep 8 × 8 and 10 × 10 as comparisons. |
| Six removable 4 × 4 tiles, two across and three high | Each tile has 16 independent actuators. Preserve spacing across seams and allow replacement of a center servo. |
| 60 mm between centers in both directions | Each tile occupies 240 × 240 mm with centers at 30, 90, 150 and 210 mm. The active face is 480 × 720 mm before framing. |
| Roughly 100 mm total depth as a design challenge | Include full extension, head, guide, base, electronics, cable bends, rear cover and mounting clearance. Measure the whole assembly. |
| About 20 mm nominal travel, lightweight rounded heads 35–45 mm across | Compare shorter strokes under shallow side lighting. The smallest travel that still makes a pose readable may save space and load. |
| Wall-mounted, occasional use, slow response acceptable | The rod moves horizontally. Gravity pulls the head sideways. Check sag, holding current and what happens when power is removed. |

These dimensions are starting points. The final pitch, stroke, head shape, budget and surface are open.

### Mechanisms to compare

Use a replaceable servo bracket, a guide supporting the head and a removable connection to the skin. Start with the plastic arm supplied with the servo (the horn) where possible. It already fits that servo's output shaft.

| Candidate | How it works | What to check |
| --- | --- | --- |
| Scotch yoke | A pin on the rotating horn slides across a slot in a guided carriage. The carriage moves toward or away from the viewer. | Slot friction and wear, pin retention, play on reversal, side clearance and printable tolerances. |
| Slider-crank | A short connecting rod joins the horn to a guided slider. | Rod angle, lateral force on the guide, joint play, depth and clearance at both ends. |
| Rack and pinion | A small gear rotates against a straight toothed bar. The Kitronik and yellow AliExpress kits are references. | Gear fit, backlash, rack length behind the panel and binding under a sideways load. |

For an ideal centered yoke or slider-crank, a 10 mm crank radius gives 20 mm across a full half-turn. Real safe angular travel may be smaller. Measure the actual horn holes and rotation, leave endpoint clearance and check height at intermediate angles. Equal angle steps can produce unequal height steps. Record a height-versus-command curve in both directions.

Before drawing final parts, establish access to a printer or fabrication service, available materials, actual servo and horn dimensions, and how much force the proposed fabric needs. Compare assembly time and fastener count across 96 copies. Avoid committing to a custom PCB while the mechanism is still open.

### First candidate · guided Scotch yoke

Mount a **180° positional SG90** sideways with its output shaft parallel to the wall. At mid-stroke the horn points up. Its smooth, retained pin runs in a vertical slot, so the guided carriage moves horizontally toward or away from the viewer. A square guide resists rotation and supports the weight of the head. With access to a printer, try two main printed parts, a replaceable servo housing with a fixed guide and a slotted carriage with an integral shaft. Keep the rounded cap and skin attachment removable.

| Side-view sketch | Starting assumption, all lengths in mm |
| --- | --- |
| Horn and pin | 12 from shaft center to pin center, 2 diameter pin. Check the supplied holes, retaining hardware and center screw clearance. |
| Slot | 2.4 wide × 9.4 overall length. The pin center moves vertically about 5.37 over the proposed sweep. Allow for pin diameter and clearance at both ends. Test fit and reversal play. |
| Guide and cap | 5 × 5 square shaft, two guide surfaces spanning 18, cap 40 across × 6 deep. |
| Depth from wall | Servo axis at 32, guide from 50 to 68, cap front at 76 retracted and 96 extended. Only 2 between guide and cap back when retracted. |

For a centered yoke with horn radius `r` and half-sweep `θ` from vertical, travel is `2 × r × sin(θ)`. A 12 mm radius needs about ±56.4° for 20 mm. If a stock hole gives 10 mm and the measured sweep allows ±60°, try 17.3 mm. Compare 12–16 mm under side lighting before lengthening the horn. [Servo command limits vary](https://www.pololu.com/blog/17/servo-control-interface-in-detail). Leave clearance at both ends.

The yoke uses the stock horn if it fits and saves the connecting rod. With the same shaft depth and a guide ahead of the joint, the 24 mm slider-crank link pushed the extended face to about 119 mm in our sketch. A custom short rack also projected to 96 mm but needs matched teeth. These are schematic layouts. Check side clearance within 60 mm, wiring, rear cover, mounting and space for electronics before claiming a fit.

Try one guided head among manually adjustable neighbors. Approach mid-height from both directions under a light skin. Aim initially for return error within 1 mm. Check a peak, a valley, sag and power-off drift. Record current and temperature while holding each pose.

## Shopping research

US prices below were seen during the discussion. AliExpress changes prices with variant, account, quantity and shipping destination. Welcome discounts were generally limited to one purchase. Crossed-out prices are comparison figures, not quotes for 96 units. Check the selected variant, delivered cost, seller-specific reviews and stock before ordering.

| Listing | What we found | Decision so far |
| --- | --- | --- |
| [Goodluck RC Store SG90 multipacks](https://www.aliexpress.us/item/3256806385982254.html) | **Choose 180°**. Four showed $1.09 welcome / $3.93 reference. Twenty showed $16 / $23, or $1.15 each at the reference price. Seller listed analog control, plastic gears, 4.2–6 V and roughly 33 × 30 × 12 mm. | Leading sample candidate. The 360° option controls continuous rotation speed. The listing gave no dependable load-current data. Verify the supplied batch. |
| [Piuae yellow linear servo kit, owner's first link](https://www.aliexpress.us/item/3256811907916356.html) | A shows the mechanism alone. **B includes the 9 g servo.** $6.92 / $9.50 reference respectively, with a $1.09 welcome offer. The drawing shows an approximately 88 mm rack. Usable stroke was unspecified. | Compare one B if available around $3–4. Check depth with the rack fully retracted and extended. |
| [Similar yellow kit](https://www.aliexpress.us/item/3256808473958712.html) | A $4.36, B $5.89. Only one B showed in stock. Some reviews covered similar items from other sellers. | Sample possibility. No reliable bulk price. |
| [Reciprocating education kit, owner's second link](https://www.aliexpress.us/item/3256813515398529.html) | About 170 mm long, two AA cells, rotating motor and rocker. No documented intermediate position control. | Pass. Adding position sensing, driver and feedback would change the economics. |
| [Kitronik 2595](https://kitronik.co.uk/products/2595-linear-actuator) at [RobotShop](https://www.robotshop.com/products/kitronik-linear-actuator-micro-servo-kit) | $6.75 for an FS90 plus acrylic linear mechanism, about 20 mm nominal travel. | Reference for cost, ease of assembly, smoothness and repeatability. |

**Small comparison order if needed:** four 180° SG90s, one or two complete yellow B kits and one or two Kitroniks. Check what's already on hand first. Keep the Maestro as the common controller if available. A battery pack and controller experiments can wait until there is a working mechanical pixel.

Search MakerWorld, Printables and Thingiverse for `SG90 Scotch yoke`, `SG90 linear slider`, `SG90 rack and pinion` or `servo rotary to linear converter`. Check the motor type in each parts list. On AliExpress try `SG90 180 degree 20pcs`, `9g linear servo robot arm kit`, `MG90S 180 degree metal gear` or `RC micro linear servo 20mm stroke PWM`. Chinese search terms include `9g 舵机直线推杆`, `SG90 舵机齿条直线运动` and `微型电动推杆 带位置反馈`.

## One servo on the bench

**Allow $30–50 for bench power if we already have a Mini Maestro 24.** The [Mean Well GST60A05-P1J](https://www.digikey.com/en/products/detail/mean-well-usa-inc/GST60A05-P1J/7703709) was $19.40. Allow for the AC cord, a current-rated 5.5 × 2.1 mm connection, protection and a reachable DC cutoff. Confirm the actual servo accepts regulated 5 V.

~~~text
Computer → USB → Mini Maestro 24 logic
5 V / 6 A adapter → protection → cutoff → Maestro servo power terminal (+ and −)
Maestro channel 0 → one unloaded SG90 (signal, power and ground)
~~~

Follow [Pololu's USB power diagram](https://www.pololu.com/docs/0J40/7.a). Leave VIN and the VSRV=VIN jumper disconnected. This bench setup uses the Maestro's shared servo power traces, which [Pololu estimates at about 6 A total](https://forum.pololu.com/t/mini-maestro-servo-controller-max-current/20233). Start with one motor. Check the wiring limits, loaded current and voltage at the farthest plug before adding more. **Never feed 24 V to the Maestro or an SG90.**

[TowerPro's analog SG90 page](https://towerpro.com.tw/product/sg90-analog/) lists 4.8 V and omits current. [ProtoSupplies](https://protosupplies.com/product/servo-motor-micro-sg90/) reports about 10 mA idle, 100–250 mA moving and 360 mA stalled for its version at 5 V. Our AliExpress batch could differ. Measure startup, reversal and holding under the skin. Never deliberately stall a servo.

## Lower-cost power for one tile

A Matek board reduces 24 V to 5 V and distributes it to servo plugs. The Maestro still tells each servo where to move. **Prefer two identical SVPDB-12S boards, eight servos per board.** Three smaller boards save only $3.13 at the advertised prices and require a third power branch.

| AliExpress US listing | Manufacturer specifications and socket count | Board cost for 16 servos |
| --- | --- | ---: |
| [SVPDB-12S at $16.25](https://www.aliexpress.us/item/3256810366570317.html) or [second seller at $26.95](https://www.aliexpress.us/item/3256809548640925.html) | [9–55 V input, 5 V default, 12 A continuous](https://www.mateksys.com/?portfolio=svpdb-12s), [10 servo connections](https://www.mateksys.com/wp-content/uploads/2023/05/SVPDB-12S_5.jpg) | 2 × $16.25 = $32.50 or 2 × $26.95 = $53.90 |
| [SVPDB-8S at $9.79](https://www.aliexpress.us/item/3256812921024835.html) | [5.5–36 V input, 5 V default, 4 A continuous](https://www.mateksys.com/?portfolio=svpdb-8s), [6 servo connections](https://www.mateksys.com/wp-content/uploads/2022/07/SVPDB-8S_5.jpg) | 3 × $9.79 = $29.37 |

AliExpress showed search prices and required sign-in for product details. Confirm model, authenticity, quantity, shipping and price before ordering. The [standalone $6.39 converter](https://www.aliexpress.us/item/3256809928308152.html) advertised 5 V / 10 A. [RCNUN from $4.42](https://www.aliexpress.us/item/3256808066041263.html) offered 3, 5 and 10 A options. Neither includes servo sockets. The 10 A price and sustained performance are unverified.

### How the two boards connect

~~~text
Enclosed 24 V / 90 W adapter → protected feed → DC cutoff
    ├─ protected branch A → Matek A → sockets 1–8 → upper two rows
    └─ protected branch B → Matek B → sockets 1–8 → lower two rows

Computer → USB → Maestro
    ├─ channels 0–7  + ground → Matek A inputs 1–8
    └─ channels 8–15 + ground → Matek B inputs 1–8
~~~

- Each Matek gets 24 V positive at VBAT and a rated return at G. The Maestro supplies **signals and a common ground only**. Leave its servo power input, positive pins, VIN and VSRV=VIN jumper disconnected. Keep the two 5 V outputs separate. Each servo uses all three wires.
- Matek supplies loose pins for the 12S. Budget for soldering the pins and power leads or look for assembly service. Neither model protects against reversed input polarity. Disconnect power before wiring. Check input polarity and verify 5 V between Vx and G on both boards with the servos unplugged.
- **The adapter limits both boards together.** Two 12 A outputs at 5 V would need 120 W before losses. The proposed 90 W brick cannot supply that. Verify simultaneous demand, voltage drop, heating, fault protection and safe restart after the 12S recovers from an overload. A fuse may miss one jammed servo.

### Power budget in US dollars

| Item | Per tile |
| --- | ---: |
| [Mean Well GST90A24-P1M, 24 V / 90 W](https://www.digikey.com/en/products/detail/mean-well-usa-inc/GST90A24-P1M/7703720) | $30.80 |
| Two SVPDB-12S boards at the lower price | $32.50 |
| [AC cord](https://www.digikey.com/en/products/detail/unc-group/PWCD-515PC13-10A-06F-BLK/12760138) and [Tensility 5.5 × 2.5 mm inlet](https://www.digikey.com/en/products/detail/tensility/54-00152/9829988) | $11.97 |
| [DC switch](https://www.digikey.com/en/products/detail/e-switch/R711FA1-SXXXNBDNNX/4552409) and two [three-way connectors](https://www.digikey.com/en/products/detail/wago-corporation/221-413/13549610) | $10.03 |
| [Five prewired fuse holders](https://www.aliexpress.us/item/3256801195985838.html) and fuse allowance | $7.21 + $1.40 |
| Wire, terminals, insulation and strain relief | $15–30 |
| **Power only, lower board price** | **$108.91–123.91** |
| **Power only, second seller** | **$130.31–145.31** |

The separate goBILDA converters, boards and XT30 leads cost $96.94 together. Two Matek boards at $32.50 save $64.44. The cheaper holder pack saves another $18.47 against four [$6.42 holders](https://www.digikey.com/en/products/detail/littelfuse-commercial-vehicle-products/0FHM0001LXN/3427064). That brings the itemized **$191.82–206.82** power estimate down by **$82.91 per tile**, or about **$497 across six**.

The integrated boards change where protection can go. The fuse budget is a placeholder. Review holder quality, fuse placement and ratings before building.

These estimates exclude servos, mechanisms, controller, signal cables, structure, lighting, tools, labor, shipping and tax. The 16-servo design still requires software changes beyond the current 1 × 8 hardware output.

## A reference tile using off-the-shelf boards

This earlier Kitronik and goBILDA estimate covers a complete tile and uses a rough wiring allowance. Keep it for comparison. The wiring below applies to the separate goBILDA boards. The channel map also works for the two Matek boards.

~~~text
PC ── USB ── Mini Maestro 24 (logic powered by USB)
              ├─ channels 0–7  + ground ──► distribution A ──► upper eight servos
              └─ channels 8–15 + ground ──► distribution B ──► lower eight servos

Enclosed 24 V brick ── DC disconnect ──┬─ protected branch A ── 5 V converter A ──► A
                                      └─ protected branch B ── 5 V converter B ──► B
~~~

| Front view, left to right | Maestro channels | Distribution board ports |
| --- | --- | --- |
| Top row | 0, 1, 2, 3 | A1–A4 |
| Second row | 4, 5, 6, 7 | A5–A8 |
| Third row | 8, 9, 10, 11 | B1–B4 |
| Bottom row | 12, 13, 14, 15 | B5–B8 |

From behind, left and right reverse. Label the harness by front position. Put the control boards on a removable ventilated tray and keep the camera, lighting, outer frame and shared detachable skin separate from the tiles.

### Important wiring distinctions

- [Pololu estimates about 6 A for the shared Maestro servo traces](https://forum.pololu.com/t/mini-maestro-servo-controller-max-current/20233). The 24 channels describe control capacity. In this tile proposal, motor current bypasses the Maestro. Leave its servo positive pins, VIN and VSRV=VIN jumper disconnected. Follow [Pololu's separate power guidance](https://forum.pololu.com/t/maestro-mini-12-powering-servos-from-different-sources/6772/2).
- Run **signal and ground only** between the Maestro and each distribution board. Keep the motor supply returns on their rated power leads. Use all three wires from each board to its servos. Verify pin labels and polarity. The [goBILDA board](https://www.gobilda.com/servo-power-distribution-board-8-channel/) ties its positive pins together. A three-wire controller cable could join the two 5 V outputs through the Maestro. Keep the positives separate, leave power pass-throughs unused and insulated, and turn all signal-sharing switches off.
- **24 V goes only to the converter inputs.** The distribution boards pass the input voltage straight through. Set the converters to 5 V with power off. Check polarity and voltage at each output with the servos disconnected before using them. Disconnect power before changing wiring. Never put a meter in current mode across a supply.
- We considered a [Switchcraft 712A](https://www.switchcraft.com/dc-power-jack-0-100-2-5mm-pin-solder-lugs-termination/712a/) inlet, short 18 AWG copper 24 V runs, 16 AWG XT30 output leads, a DC-rated switch and [2 A, 32 V DC input branch fuses](https://www.littelfuse.com/assetdocs/littelfuse_datasheet_297_mini32v.pdf). These are unverified candidates. Check startup current, connector and wire ratings, fuse curves, output protection, heat, voltage drop and supply fault recovery. A branch fuse or serial timeout may miss a single jammed servo. Keep a reachable physical cutoff.

### Reference bill of materials for one tile

| Item | Quantity | Estimated USD |
| --- | ---: | ---: |
| Kitronik complete kit | 16 | $108.00 |
| [Mini Maestro 24 #1356](https://www.pololu.com/product/1356) | 1 | $54.95 |
| [goBILDA 3108-2827-0801 servo distribution board](https://www.gobilda.com/servo-power-distribution-board-8-channel/) | 2 | $35.98 |
| [goBILDA 3119-4444-0206 screw-terminal converter](https://www.gobilda.com/6a-bec-voltage-regulator-5-30v-input-3-3v-5v-6v-8-4v-12v-output-screw-terminals/) | 2 | $55.98 |
| [XT30 MH-FC leads](https://www.gobilda.com/xt30-lead-mh-fc-300mm-length/) | 2 | $4.98 |
| [Female jumper leads](https://www.pololu.com/product/1710), packs of ten | 4 | $23.80 |
| [Mean Well GST90A24-P1M](https://www.digikey.com/en/products/detail/mean-well-usa-inc/GST90A24-P1M/7703720), 24 V, 3.75 A, 90 W, center-positive 5.5 × 2.5 mm plug | 1 | $30.80 |
| Main parts subtotal | | $314.49 |
| Inlet, disconnect, protection, terminals, cables and mains cord | | $45–75 |
| Frame materials, guides, heads, fasteners and fabric | | $40–80 |
| **Approximate total** | | **$399–469** |

Six tiles plus a powered USB hub and cables ($40–80), wall frame and mounting ($70–170), shared skin and lighting ($40–100) came to roughly **$2,550–3,170**. Excludes computer, camera, shipping, tax, labor, tools, instruments and spares. Check for overlap in local and shared fabric costs.

## Can we simplify power?

**Measure the SG90s first.** [Pololu's 0.2 A unloaded and 0.6 A stalled readings](https://www.pololu.com/product/2818/specs) were for FS90s at 6 V. They do not rate an SG90 or prove that eight servos fit a 6 A bank. Slow movement may help with transients, but holding fabric tension still takes current. Do not deliberately stall a servo.

| Option | What to verify |
| --- | --- |
| Regulated 5 V adapters | Start with a small group on one suitably rated adapter. Two independent 5 V / 6 A adapters per tile could eliminate converters if measured peaks, connector ratings and voltage at the farthest servo allow. Twelve bricks across six tiles would be awkward. |
| Rechargeable AA experiment | The owner is open to batteries for occasional use. Consider a protected 4-cell, 4.8 V nominal NiMH RC receiver pack with rated leads and a matching charger. Check full-charge and loaded voltage against the actual servo range. Start with one servo, then a few. Two such packs per tile would mean 48 cells across the wall if eight servos per pack prove feasible. Keep packs accessible and positive rails separate. |
| Ordinary alkaline AAs | Poor candidate for an entire tile. [Energizer E91](https://data.energizer.com/pdfs/E91NA0426.pdf) lists 0.15–0.30 Ω fresh per cell. Four in series could lose roughly 1.2–2.4 V at 2 A by a simple resistance estimate, before holder losses. Short sessions do not eliminate peak demand. |
| 24 V brick per tile | Two 5 V / 6 A converters have 60 W combined nominal output capacity. At 80–90% assumed efficiency, full output takes about 67–75 W from the 90 W brick. Verify continuous capacity, cooling and ripple under load. Lighting excluded. |
| Central 24 V distribution later | At 90% assumed efficiency six fully loaded tiles would take roughly 400 W or 16.7 A at 24 V. The proposed 24 V / 20 A supply is only a sizing example. Obtain an experienced review of fault protection, thermal behavior, power distribution and wall mounting before installation. Keep mains inside certified enclosed equipment. |

Four 2,000 mAh NiMH cells in series still provide 2 Ah, about 9.6 Wh nominal. At 2 A average that suggests one hour ideally. Actual usable time depends on voltage sag, cutoff, cell condition and load. Capacity alone cannot establish peak current capability. See [Pololu on servo batteries](https://www.pololu.com/blog/12/introduction-to-servos) and [Panasonic on NiMH cells](https://www.panasonic.com/global/energy/products/eneloop/en/faq.html).

## Cost targets and controller alternatives

At $1.15 per SG90 plus an assumed $0.50–1.50 per DIY mechanism, **$1.65–2.65 per pixel** would put 16 at $26.40–42.40 and 96 at $158.40–254.40, before waste and labor. A 20-pack at $23 would cover a tile and four spare motors. Count pack rounding, failed prints, rods, guides, screws, assembly and calibration time when comparing against $648 for 96 Kitroniks.

The **$187 tile** was a stretch estimate. It allowed $42 for actuators, $10 for control, $20 for distribution, $40 for power, $10 for signal wiring, $25 for protection and miscellaneous wiring, and $40 for structure. Six would cost $1,122 before shared hardware and other exclusions. Replacing only the actuators in the reference tile saves about $66–82 per tile. Reaching $187 also requires cheaper electronics.

- Start with the Maestro if available. Six USB controllers on a powered hub with explicit device mappings could serve the wall. Test timing and behavior if a single tile disappears.
- A [$3.75 PCA9685 board](https://www.aliexpress.us/item/3256813296223033.html) generates [16 PWM signals over I²C](https://www.nxp.com/products/power-management/lighting-driver-and-controller-ics/led-drivers/16-channel-12-bit-pwm-fm-plus-ic-bus-led-driver%3APCA9685). It needs a host such as a Pico. An RP2040 might also generate the signals directly. Both paths need firmware, timeout handling and verified motor power distribution.
- A [$24.09 32-channel USB/UART board](https://www.aliexpress.us/item/3256808828119898.html) could cover two tiles on paper. Protocol, macOS/Windows support, limits, timeouts and power ratings remain unverified.
- Longer term, consider Servo 2040, RS-485 or a custom board integrating control, monitoring and protection. The $60–100 electronics target per tile needs quotes. See the [brainstorm](brainstorm.md#control).

## Evidence to collect before scaling

1. Compare one guided SG90 pixel with a complete kit at the intended wall orientation. Measure retracted and extended depth, usable stroke, return error, lateral play, friction, noise and power-off behavior.
2. Mock up a 2 × 2 section on 60 mm centers. Check cable routing, fastener access, collisions and removal of one actuator. Compare bare heads, loose fabric and light attachment to each head. Try flexible links only if they improve the visible shape.
3. During short supervised tests, measure holding current, startup and reversal peaks, minimum voltage at the farthest servo and temperature with and without the skin. Use equipment that can capture brief transients. Cut power for binding, persistent buzzing, abnormal heating or supply instability.
4. With suitable controls and validated power, compare slow waves, simultaneous motion, a checkerboard, a lone high pixel and a lone valley. Start with small differences. Check shadows and pose recognition under real room lighting before multiplying the design by six.

**Suggested opening for the next conversation**

> Read the project brief, hardware handoff and system architecture. Can one preassembled USB controller take external regulated 5 V, power and independently position 16 SG90s, and shut down safely if communication stops? Check the board and connector current limits, macOS and Windows support, soldering required and complete cost against the Maestro plus two Matek boards. Check what we already have before buying anything.
