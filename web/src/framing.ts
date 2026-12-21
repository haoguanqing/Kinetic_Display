// Camera framing for the grid view, kept free of Three.js so it can be tested directly. Lengths in mm.

/** Radius of a sphere around a box of these dimensions. */
export function sceneRadius(width: number, depth: number, height: number): number {
  return Math.hypot(width, depth, height) / 2;
}

/**
 * Distance at which a sphere of this radius fits the view, with a 5% margin. The field of view is
 * vertical; aspect is width / height of the area the scene must fit in.
 */
export function fitDistance(radius: number, fovDegrees: number, aspect: number): number {
  const halfVertical = (fovDegrees * Math.PI) / 360;
  const halfHorizontal = Math.atan(Math.tan(halfVertical) * aspect);
  return (radius / Math.sin(Math.min(halfVertical, halfHorizontal))) * 1.05;
}

/**
 * Clipping planes and a zoom-out limit for a camera `distance` from the centre of a scene of this
 * radius. The scene stays between the planes from anywhere up to maxDistance, and near is kept a fixed
 * fraction of far so depth precision doesn't depend on the grid size.
 */
export function clipping(radius: number, distance: number): { near: number; far: number; maxDistance: number } {
  const maxDistance = Math.max(distance, radius) * 4;
  const far = maxDistance + radius * 2;
  return { near: far / 10000, far, maxDistance };
}
