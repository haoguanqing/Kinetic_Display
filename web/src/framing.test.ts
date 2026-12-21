import { describe, expect, it } from "vitest";
import { clipping, fitDistance, sceneRadius } from "./framing";

const FOV = 40;
const OLD_FAR_PLANE = 20000;

describe("camera framing", () => {
  it("keeps a 1 x 512 row between the clipping planes", () => {
    const spacing = 30;
    const radius = sceneRadius(513 * spacing, 2 * spacing, 12 + 20);
    const distance = fitDistance(radius, FOV, 1.3);
    expect(distance + radius).toBeGreaterThan(OLD_FAR_PLANE); // the old fixed plane cut this row off
    const { near, far } = clipping(radius, distance);
    expect(near).toBeLessThan(distance - radius);
    expect(far).toBeGreaterThan(distance + radius);
  });

  it.each([50, 140, 7700])("lets a scene of radius %d zoom out past the framed view and stay drawn", (radius) => {
    const distance = fitDistance(radius, FOV, 1.3);
    const { far, maxDistance } = clipping(radius, distance);
    expect(maxDistance).toBeGreaterThan(distance);
    expect(far).toBeGreaterThanOrEqual(maxDistance + radius);
  });

  it("fits the sphere to the narrower field of view", () => {
    // A wide area is limited by the 20° vertical half-angle: 100 / sin(20°), plus a 5% margin.
    expect(fitDistance(100, FOV, 2)).toBeCloseTo(307.0, 1);
    // A narrow area is limited horizontally, so the camera moves back.
    expect(fitDistance(100, FOV, 0.5)).toBeGreaterThan(fitDistance(100, FOV, 2));
  });
});
