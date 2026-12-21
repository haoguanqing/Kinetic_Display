# Programmable Kinetic Display

Imagine standing in front of a piece of wall art in the living room and raising one hand. A moment later, the surface rises out of the frame in the shape of your body, including the raised arm. As you move, the relief follows you at an unhurried pace.

**The test is whether you recognize your own pose in the moving surface.** A convincing wave demonstrates motion, but it tells us little about whether the display can show the gap between an arm and a torso.

## What the finished display needs to do

- **Show a person in physical relief.** A camera supplies the image. The display needs enough independent control over local heights to reproduce changing poses. It should also play programmable waves, ripples and other effects.
- **Run person segmentation locally.** Separating the person from the background must work on the local machine without sending camera images to a remote service. No cloud inference or cloud fallback. The choice of model is open.
- **Fit on a living room wall in a small apartment.** Consider the depth and weight of the whole assembly, access for repairs, and how the surface hangs when power is off. A tabletop bench setup is fine for experiments.
- **Move smoothly.** A visible delay is acceptable. Slow, relaxed motion suits the piece. Occasional use is the expectation. Noise and continuous all-day operation are low priorities for now.
- **Stay affordable as a DIY build.** The budget is limited, with the exact amount still open. Off-the-shelf parts are welcome. Count power distribution, structure, wiring, assembly and maintenance alongside the actuators.

## What to try first

Test the camera-driven silhouette in the simulator before committing to a full physical grid. The preferred starting layout is **8 columns wide by 12 rows tall** (96 positions). The software takes rows first, so use `rows=12, cols=8`. Compare 8 × 8 for cost and 10 × 10 for a wider field at a similar pixel count to the portrait layout.

The final resolution is open. Compare full-body and upper-body framing from a realistic viewing distance. A skin or flexible structure might soften visible steps, but it must preserve enough relief to distinguish poses.

**The main uncertainty is hardware feasibility.** Before buying a panel's worth of parts, find out whether the mechanism fits, the surface can form recognizable shapes under real lighting, and the array can be powered and serviced safely within budget. The [brainstorm](brainstorm.md) collects ways to answer those questions.

## How this relates to the prototype

The [design guide](Kinetic_Display_Prototype_EN_revised.md) governs the current simulator and 1 × 8 physical row. It defers camera input and leaves bench orientation open. The finished piece has a camera and hangs on a wall. The row lets us learn about motion, load and materials without committing to a final actuator or controller.

The [implementation plan](implementation_plan.md) is the sole record of software milestones and their status. This brief describes the destination and adds no scheduled work.
