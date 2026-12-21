# Ideas for the kinetic mirror

These are possibilities, rough calculations and experiments. The [project brief](project_brief.md) records what we want to build. Treat the numbers below as estimates until we have measurements from the assembled display.

## Can someone recognize their pose?

Use the same few poses throughout the experiments. Try arms down, one hand raised, both arms spread, and a bent elbow with a small gap between arm and body. Ask someone who hasn't seen the input to copy the pose from the display. Which details disappear first?

### Compare layouts in the simulator

Keep the person's apparent height the same across layouts. Then try a closer upper-body crop. Portrait gives us more samples down the body, but outstretched hands can leave the frame.

| Columns × rows | Positions | Approximate face at 50–60 mm spacing | Kits alone at $6.75 each |
| --- | ---: | --- | ---: |
| 6 × 6 | 36 | 30–36 cm square | $243 |
| 8 × 8 | 64 | 40–48 cm square | $432 |
| 8 × 12 | 96 | 40–48 × 60–72 cm | $648 |
| 10 × 10 | 100 | 50–60 cm square | $675 |
| 12 × 12 | 144 | 60–72 cm square | $972 |

The face estimates allow half a spacing around the outer centers and exclude the frame. Check the actual kit fits in both directions. The [RobotShop kit price](https://www.robotshop.com/products/kitronik-linear-actuator-micro-servo-kit) is an illustrative US sale price. Add spares, controllers, supplies, converters, protection, cables, connectors, guides, frame, lighting, skin and mounting hardware before comparing total costs.

### Make a static version before motorizing it

Copy a promising simulated pose onto a board of manually adjustable pegs with rounded caps. Try it vertically, at the intended size and viewing distance, under the actual living room lights. This isolates the appearance of the sculpture from camera quality and servo performance.

- Compare bare heads, a loose skin, and a skin fastened to each head. Look for a recessed pixel between two extended neighbors. Can the fabric get back into the valley?
- Move a lamp from directly in front to a shallow angle above or beside the panel. Flat raised and recessed regions can look alike from the front. Try an adjustable strip hidden in the frame to emphasize slopes and shadows.
- If the pose is still hard to read, try a translucent skin with addressable backlighting. Check that the relief itself still contributes something when the lights are on.

## What connects neighboring pixels?

| Surface | Why try it? | What could go wrong? |
| --- | --- | --- |
| Four-way stretch fabric on rounded heads | A removable, low-cost continuous surface. Compare perimeter anchoring, the [guide's fabric variants](Kinetic_Display_Prototype_EN_revised.md#7-surface-experiment-and-completion) and removable attachments at each head. | Loose material bridges valleys. Fastening restores valleys but adds holding load and can reveal attachment points. |
| Flexible skeleton under fabric | Printed TPU strips or compliant joints between heads could spread curvature and resist sag. Vary strip thickness and spacing. | A stiff connection can drag neighboring heads along, erase small features or bind the mechanism. |
| Floating rigid plates | Pivot each plate near its center and connect edges flexibly. Neighboring heights could produce passive tilt and stronger highlights with one actuator per plate. | Test collisions, lateral forces, twisting and gaps at large height differences. |

A useful stress case is a single raised head surrounded by low ones, then the reverse. Start with small height differences. Compare how much force it takes to move the center with and without the surface attached.

## What makes a good wall-mounted pixel?

Measure total depth including cable bends, guides, electronics and wall clearance. Could the complete piece fit within roughly 10 cm? That's a question to test. A horizontal shaft has to support the weight of its head sideways. Try a lightweight head on a guided rod so the guide carries that load. Check sag, binding and the unpowered resting position.

| Mechanism | Reason to explore it | Main uncertainty |
| --- | --- | --- |
| [Kitronik 2595](https://kitronik.co.uk/products/2595-linear-actuator) | Baseline FS90 servo and acrylic rack with about 20 mm nominal travel. | Actual usable stroke, two-axis spacing, play, gear wear and sustained fabric tension. |
| Micro servo, crank and guided slider | Print a replaceable assembly sized for the wall. An ideal centered slider-crank with a 10 mm crank radius spans 20 mm over half a turn. | Real usable angle, nonlinear height mapping, friction, tolerances and assembly effort. |
| Geared DC motor with lead screw | Slow motion is acceptable. A suitably self-locking mechanism could hold a pose with the motor off. | Verify back-driving under load. Allow for drivers, position sensing, travel limits and homing. |
| Motorized audio fader and push-pull linkage | Position feedback and freedom to put motors farther apart than the heads. | Depth, linkage friction, motor drivers and feedback control. [MIT inFORM, pp. 7–8](https://www.olwal.com/projects/research/inform/follmer_inform_uist_2013.pdf) shows the trade-off at 900 pins. |
| Integrated linear servo | A compact reference to compare against a DIY mechanism. | The [Actuonix PQ12-R](https://www.actuonix.com/pq12-r) was about $70 each. Its [20% maximum duty cycle](https://www.actuonix.com/assets/images/datasheets/ActuonixPQ12Datasheet.pdf) matters even in a short session with repeated motion. |

Other directions worth remembering include voice coils for smooth movement, solenoids for binary positions and pneumatic actuators for lightweight moving parts. Compare holding current and control complexity for coils, impact and heat for solenoids, and valves, tubing and compressor space for pneumatics.

Directly tilting reflective plates could render a silhouette through brightness while giving up much of the relief. Long slats or a shaft with offset cams can produce beautiful waves with very few motors. They cannot independently place a hand, head and torso at arbitrary positions. See [Reuben Margolin's Square Wave](https://www.youtube.com/watch?v=PvcZ2DffaYA) for mechanical inspiration.

## Can we build and repair one repeatable module?

A 4 × 4 tile gives four tiles for 8 × 8 and six for 8 columns by 12 rows. Try replacing a center actuator without disturbing its neighbors. Check how a removable skin crosses tile seams. A 10 × 10 layout would need a different module size or partial tiles.

### Power

The number of servo signals a controller generates and the current its board can carry are separate limits. [Pololu support](https://forum.pololu.com/t/mini-maestro-servo-controller-max-current/20233) estimates about 6 A for the Mini Maestro's shared servo traces. Its 24 outputs do not establish that it can power 24 loaded servos.

[Pololu's FS90 measurements](https://www.pololu.com/product/2818/specs) at **6 V** were 0.2 A moving unloaded and 0.6 A stalled. Multiplying those figures illustrates scale only.

| Servos | All moving unloaded at 6 V | All stalled at 6 V |
| ---: | ---: | ---: |
| 8 | 1.6 A | 4.8 A |
| 16 | 3.2 A | 9.6 A |
| 64 | 12.8 A | 38.4 A |
| 96 | 19.2 A | 57.6 A |
| 100 | 20 A | 60 A |
| 144 | 28.8 A | 86.4 A |

Neither column predicts loaded operation at 5 V or guarantees a peak limit. The guide's regulated 5 V / 6 A adapter is a starting point for the row. Do not deliberately stall servos. A communication watchdog cannot detect a jammed rack.

Compare short, separately protected 5 V feeds with distributing 24 V DC and converting to 5 V near each group of motors. **Keep 24 V away from the servos.** For example, a 5 V group drawing 8 A uses 40 W. A 90% efficient converter draws about 1.85 A at 24 V for that load. The short output path still carries 8 A, and the converter dissipates about 4.4 W.

- Consider two groups of eight per tile. Check converter capacity at the actual input voltage, enclosure temperature and airflow. [Pololu's 5 V regulator](https://www.pololu.com/product/2866) illustrates the ratings to examine.
- Budget for enclosed certified supplies, protected branches, rated connectors, strain relief and a reachable physical motor-power disconnect. Check voltage drop through both conductors and connectors. Have the full power and wall-mount design reviewed before installation.
- Staggering startup and smoothing motion may reduce coincident peaks. Wiring and fault protection still need to handle failures. A branch fuse may never trip for one jammed servo.

### Control

- Keep the Maestro for signals and consider [separate servo power with a shared ground reference](https://forum.pololu.com/t/maestro-mini-12-powering-servos-from-different-sources/6772/2).
- Alternatively, evaluate a local controller per tile. The [Pimoroni Servo 2040](https://shop.pimoroni.com/en-us/products/servo-2040) has 18 outputs, voltage and current sensing, and a 10 A continuous external input rating. Check the complete power path and USB back-powering precautions before assuming it can drive a loaded tile.
- A USB to RS-485 link could carry addressed frames to synchronized tiles. Local firmware could enforce calibration, travel limits, timeouts and fault handling. Decide what happens to the whole surface if one tile loses power or communication.

## What can we learn with the eight actuators?

Use the row to measure usable travel, repeatability, current while holding and moving, brief peaks during reversals, voltage at the farthest servo, temperature, buzz and assembly time. Repeat with the skin attached. Keep tests short and supervised. Use instruments fast enough to capture brief peaks.

Rearrange the same parts on an unpowered 2 × 4 mock-up to check packing, cable routing and access. The current hardware driver accepts only a 1 × 8 row. A physical mock-up does not change that restriction.

Count cycles as well as hours. One four-second wave repeated for 20 minutes gives 300 cycles for a pixel moving once per wave. Track play, sticking and changes in calibration over repeated sessions.

## What can software contribute?

Try the camera path in simulation with hardware disconnected. Keep person segmentation local. Compare a raw person mask with a simplified figure built from pose landmarks. [MediaPipe Image Segmenter](https://ai.google.dev/edge/mediapipe/solutions/vision/image_segmenter) and [Pose Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker) are candidates. Verify inference with networking disabled after installation.

1. Mirror the image and compare fixed framing with a stabilized crop. Check whether recentering hides a sideways step.
2. Try thickening thin limbs, enlarging the head slightly and preserving gaps before reducing resolution.
3. Average the mask over each cell. At 35% coverage, request a normalized height of 0.35. Compare this with a binary silhouette.
4. Smooth changes over time. Try response times around 0.3–1.5 seconds and compare with an intentional delay. Check for jitter, disappearing gestures and lingering trails.
5. Feed normalized heights through the existing `Frame` and motion limiter. Compare the simulated surface against the manually set pegs. A smooth rendering cannot establish real travel, force or fabric behavior.
