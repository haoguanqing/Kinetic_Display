// @vitest-environment happy-dom
import { beforeEach, describe, expect, it } from "vitest";
import { Controls, fitAmplitude } from "./controls";
import type { GridView } from "./gridView";
import type { ClientRequest, HardwareStatus, StateMessage } from "./protocol";

// The panel uses only these from the 3D view; the real view needs WebGL.
const fakeView = { cols: 8, select() {}, view3d() {}, viewSide() {}, setLayout() {} } as unknown as GridView;

const NO_HARDWARE: HardwareStatus = {
  available: false,
  state: "unavailable",
  error: null,
  armed_channels: 0,
  simulated: false,
};

const STATE: StateMessage = {
  type: "state",
  v: 3,
  effect: "wave",
  playing: true,
  rows: 1,
  cols: 8,
  params: { wavelength: 8, travel_speed: 2, amplitude: 0.5, offset: 0.5, direction: 0 },
  limits: { wavelength: [2, 1024], travel_speed: [0, 20], amplitude: [0, 0.5], offset: [0, 1], direction: [-180, 180] },
  ripple_center: null,
  max_cells: 4096,
  hardware: NO_HARDWARE,
};

let controls: Controls;
let sent: ClientRequest[];

beforeEach(() => {
  document.body.innerHTML = "";
  sent = [];
  controls = new Controls(document.body, (request) => sent.push(request), fakeView, { spacing: 30, travel: 20 });
  controls.showFrame({
    type: "frame",
    v: 3,
    seq: 0,
    t: 0,
    rows: 1,
    cols: 8,
    heights: [0.5, 0.9, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5],
  });
  controls.select(1);
});

function input(name: string, type: "number" | "range" = "range"): HTMLInputElement {
  return document.querySelector<HTMLInputElement>(`input[name="${name}"][type="${type}"]`)!;
}

function button(text: string): HTMLButtonElement {
  return [...document.querySelectorAll("button")].find((b) => b.textContent === text)!;
}

function enter(field: HTMLInputElement | HTMLSelectElement, value: string, event: "input" | "change"): void {
  field.value = value;
  field.dispatchEvent(new Event(event));
}

describe("pixel height number field", () => {
  it("sends nothing while a value is being typed", () => {
    for (const value of ["", "0.", "0.4"]) enter(input("pixel-height", "number"), value, "input");
    expect(sent).toEqual([]);
  });

  it("sends the value once it is committed", () => {
    enter(input("pixel-height", "number"), "0.4", "change");
    expect(sent).toEqual([{ type: "set_pixels", pixels: [{ row: 0, col: 1, height: 0.4 }] }]);
  });

  it.each(["", "1.5", "-0.1", "abc"])("ignores %j on commit and shows the current height again", (value) => {
    enter(input("pixel-height", "number"), value, "change");
    expect(sent).toEqual([]);
    expect(input("pixel-height", "number").value).toBe("0.90");
  });
});

describe("pixel height slider", () => {
  it("sends while it is dragged", () => {
    enter(input("pixel-height"), "0.3", "input");
    expect(sent).toEqual([{ type: "set_pixels", pixels: [{ row: 0, col: 1, height: 0.3 }] }]);
  });
});

describe("wave settings", () => {
  beforeEach(() => controls.showState(STATE));

  it("shows the period as wavelength / travel speed", () => {
    expect(document.querySelector(".period")!.textContent).toBe("Period: 4.0 s");
    controls.showState({ ...STATE, params: { ...STATE.params, travel_speed: 0 } });
    expect(document.querySelector(".period")!.textContent).toBe("Period: stopped");
  });

  it("uses a logarithmic wavelength slider", () => {
    enter(input("wavelength"), String(Math.log10(16)), "input");
    expect(sent).toEqual([{ type: "set_effect", effect: "wave", params: { wavelength: 16 } }]);
  });

  it("shrinks the amplitude to fit when the offset moves near the top", () => {
    enter(input("offset"), "0.8", "input");
    expect(sent).toEqual([{ type: "set_effect", effect: "wave", params: { offset: 0.8, amplitude: 0.2 } }]);
  });

  it("sends the largest amplitude the offset allows", () => {
    controls.showState({ ...STATE, params: { ...STATE.params, offset: 0.7, amplitude: 0.1 } });
    enter(input("amplitude"), "0.5", "input");
    expect(sent).toEqual([{ type: "set_effect", effect: "wave", params: { amplitude: 0.3 } }]);
  });

  it("keeps a ripple running when a slider moves", () => {
    controls.showState({ ...STATE, effect: "ripple" });
    enter(input("travel_speed"), "3", "input");
    expect(sent).toEqual([{ type: "set_effect", effect: "ripple", params: { travel_speed: 3 } }]);
  });
});

describe("fitAmplitude", () => {
  it("keeps offset ± amplitude within [0, 1] in the server's arithmetic", () => {
    for (let o = 0; o <= 100; o++) {
      for (let a = 0; a <= 50; a++) {
        const offset = o / 100;
        const fitted = fitAmplitude(a / 100, offset);
        expect(fitted).toBeLessThanOrEqual(a / 100);
        expect(offset + fitted).toBeLessThanOrEqual(1);
        expect(offset - fitted).toBeGreaterThanOrEqual(0);
      }
    }
  });

  it("changes nothing when the amplitude already fits", () => {
    expect(fitAmplitude(0.5, 0.5)).toBe(0.5);
    expect(fitAmplitude(0.29, 0.71)).toBe(0.29);
  });
});

describe("hardware", () => {
  const hardware = (status: Partial<HardwareStatus>): StateMessage => ({
    ...STATE,
    hardware: { available: true, state: "disconnected", error: null, armed_channels: 0, simulated: false, ...status },
  });
  const hardwareText = () => document.querySelector(".hardware-state")!.textContent;

  it("shows no hardware controls in simulation only", () => {
    controls.showState(STATE);
    expect(button("Arm").closest("div")!.hidden).toBe(true);
    expect(hardwareText()).toContain("Not available");
  });

  it("sends the hardware commands", () => {
    controls.showState(hardware({ state: "disconnected" }));
    button("Arm").click();
    controls.showState(hardware({ state: "running" }));
    button("Stop").click();
    button("Disconnect").click();
    expect(sent).toEqual([{ type: "hw_arm" }, { type: "hw_stop" }, { type: "hw_disconnect" }]);
  });

  it.each([
    ["disconnected", { Arm: true, Stop: false, Disconnect: false }],
    ["arming", { Arm: false, Stop: true, Disconnect: true }],
    ["armed", { Arm: false, Stop: true, Disconnect: true }],
    ["running", { Arm: false, Stop: true, Disconnect: true }],
    ["paused", { Arm: false, Stop: true, Disconnect: true }],
    ["stopping", { Arm: false, Stop: false, Disconnect: true }],
    ["stopped", { Arm: true, Stop: false, Disconnect: true }],
    ["off", { Arm: true, Stop: false, Disconnect: true }],
  ] as const)("in %s, enables %j", (state, enabled) => {
    controls.showState(hardware({ state }));
    for (const [name, on] of Object.entries(enabled)) expect(button(name).disabled).toBe(!on);
  });

  it("offers Arm only on the 1 × 8 grid", () => {
    controls.showState({ ...hardware({ state: "disconnected" }), rows: 8, cols: 8 });
    expect(button("Arm").disabled).toBe(true);
  });

  it.each(["arming", "armed", "running", "stopped", "off"] as const)(
    "locks the grid unless the hardware is disconnected (%s)",
    (state) => {
      controls.showState(hardware({ state }));
      expect(button("Apply").disabled).toBe(true);
      expect(input("rows", "number").disabled).toBe(true);
    },
  );

  it("unlocks the grid once disconnected", () => {
    controls.showState(hardware({ state: "running" }));
    controls.showState(hardware({ state: "disconnected" }));
    expect(button("Apply").disabled).toBe(false);
  });

  it("plays armed hardware even while the engine is already playing", () => {
    controls.showState({ ...hardware({ state: "armed" }), playing: true });
    expect(button("Play").disabled).toBe(false);
    button("Play").click();
    expect(sent).toEqual([{ type: "play" }]);
  });

  it("plays armed hardware in manual mode too", () => {
    controls.showState({ ...hardware({ state: "armed" }), effect: "manual" });
    expect(button("Play").disabled).toBe(false);
  });

  it("shows arming progress and a simulated controller", () => {
    controls.showState(hardware({ state: "arming", armed_channels: 3, simulated: true }));
    expect(hardwareText()).toContain("arming");
    expect(hardwareText()).toContain("3 of 8");
    expect(hardwareText()).toContain("simulated");
  });

  it("keeps showing a latched fault", () => {
    controls.showState(hardware({ state: "off", error: "Maestro reported errors 0x0020" }));
    expect(document.querySelector(".hardware-error")!.textContent).toContain("0x0020");
    controls.showState(hardware({ state: "arming" }));
    expect(document.querySelector(".hardware-error")!.textContent).toBe("");
  });
});

describe("ripple", () => {
  beforeEach(() => controls.showState(STATE));

  it("switches to the ripple from the effect menu", () => {
    enter(document.querySelector("select")!, "ripple", "change");
    expect(sent).toEqual([{ type: "set_effect", effect: "ripple" }]);
  });

  it("moves the centre to the selected head", () => {
    button("Centre on selected head").click();
    expect(sent).toEqual([{ type: "set_effect", effect: "ripple", params: { center: { row: 0, col: 1 } } }]);
  });

  it("moves the centre back to the middle", () => {
    button("Centre in the middle").click();
    expect(sent).toEqual([{ type: "set_effect", effect: "ripple", params: { center: null } }]);
  });
});
