// Message shapes shared with kinetic/protocol.py and kinetic/engine.py (guide §2).

export const PROTOCOL_VERSION = 3; // must match kinetic/engine.py

export type Effect = "wave" | "ripple" | "manual";

/** Shared by the wave and the ripple. Lengths are in heads; direction is in degrees (wave only). */
export interface WaveParams {
  wavelength: number;
  travel_speed: number;
  amplitude: number;
  offset: number;
  direction: number;
}

export interface Cell {
  row: number;
  col: number;
}

export interface FrameMessage {
  type: "frame";
  v: number;
  seq: number;
  t: number;
  rows: number;
  cols: number;
  heights: number[];
}

export interface StateMessage {
  type: "state";
  v: number;
  effect: Effect;
  playing: boolean;
  rows: number;
  cols: number;
  params: WaveParams;
  limits: Record<keyof WaveParams, [number, number]>;
  ripple_center: Cell | null; // null is the grid's middle
  max_cells: number;
  hardware: HardwareStatus;
}

/** kinetic/hardware.py's states; "unavailable" when the server runs without hardware. */
export type HardwareState =
  | "unavailable"
  | "disconnected"
  | "arming"
  | "armed"
  | "running"
  | "paused"
  | "stopping"
  | "stopped"
  | "off";

export interface HardwareStatus {
  available: boolean;
  state: HardwareState;
  error: string | null; // a fault stays here until the next successful arm
  armed_channels: number;
  simulated: boolean; // --fake-hardware
}

export interface ErrorMessage {
  type: "error";
  v: number;
  message: string;
  request: string | null;
}

export type ServerMessage = FrameMessage | StateMessage | ErrorMessage;

export interface Pixel {
  row: number;
  col: number;
  height: number;
}

/** A browser → server message without its version field; Connection.send adds it. */
export type ClientRequest =
  | { type: "play" }
  | { type: "pause" }
  | { type: "set_effect"; effect: "wave"; params?: Partial<WaveParams> }
  | { type: "set_effect"; effect: "ripple"; params?: Partial<WaveParams> & { center?: Cell | null } }
  | { type: "set_effect"; effect: "manual" }
  | { type: "set_grid"; rows: number; cols: number }
  | { type: "set_pixels"; pixels: Pixel[] }
  | { type: "hw_arm" }
  | { type: "hw_stop" }
  | { type: "hw_disconnect" };
