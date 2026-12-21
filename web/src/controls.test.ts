// @vitest-environment happy-dom
import { beforeEach, describe, expect, it } from "vitest";
import { Controls } from "./controls";
import type { GridView } from "./gridView";
import type { ClientRequest } from "./protocol";

// The panel uses only these from the 3D view; the real view needs WebGL.
const fakeView = { cols: 8, select() {}, view3d() {}, viewSide() {}, setLayout() {} } as unknown as GridView;

let sent: ClientRequest[];
let numberField: HTMLInputElement;
let slider: HTMLInputElement;

beforeEach(() => {
  document.body.innerHTML = "";
  sent = [];
  const controls = new Controls(document.body, (request) => sent.push(request), fakeView, { spacing: 30, travel: 20 });
  controls.showFrame({
    type: "frame",
    v: 1,
    seq: 0,
    t: 0,
    rows: 1,
    cols: 8,
    heights: [0.5, 0.9, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5],
  });
  controls.select(1);
  numberField = document.querySelector<HTMLInputElement>('input[name="pixel-height"][type="number"]')!;
  slider = document.querySelector<HTMLInputElement>('input[name="pixel-height"][type="range"]')!;
});

function enter(field: HTMLInputElement, value: string, event: "input" | "change"): void {
  field.value = value;
  field.dispatchEvent(new Event(event));
}

describe("pixel height number field", () => {
  it("sends nothing while a value is being typed", () => {
    enter(numberField, "", "input");
    enter(numberField, "0.", "input");
    enter(numberField, "0.4", "input");
    expect(sent).toEqual([]);
  });

  it("sends the value once it is committed", () => {
    enter(numberField, "0.4", "change");
    expect(sent).toEqual([{ type: "set_pixels", pixels: [{ row: 0, col: 1, height: 0.4 }] }]);
  });

  it.each(["", "1.5", "-0.1", "abc"])("ignores %j on commit and shows the current height again", (value) => {
    enter(numberField, value, "change");
    expect(sent).toEqual([]);
    expect(numberField.value).toBe("0.90");
  });
});

describe("pixel height slider", () => {
  it("sends while it is dragged", () => {
    enter(slider, "0.3", "input");
    expect(sent).toEqual([{ type: "set_pixels", pixels: [{ row: 0, col: 1, height: 0.3 }] }]);
  });
});
