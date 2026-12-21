// Message shapes shared with kinetic/protocol.py and kinetic/engine.py (guide §2).

export const PROTOCOL_VERSION = 1;

export type Effect = "wave" | "manual";

export interface WaveParams {
  speed: number;
  period: number;
  amplitude: number;
  offset: number;
  cycles_x: number;
  cycles_y: number;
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
  max_cells: number;
  hardware: string;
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
  | { type: "set_effect"; effect: "manual" }
  | { type: "set_grid"; rows: number; cols: number }
  | { type: "set_pixels"; pixels: Pixel[] };
