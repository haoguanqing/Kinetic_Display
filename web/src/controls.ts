import type { GridView, Layout } from "./gridView";
import type { Cell, ClientRequest, FrameMessage, StateMessage, WaveParams } from "./protocol";

// The wavelength spans 2–1024 heads, so its slider is logarithmic; otherwise everything useful would sit
// in the first few pixels.
const WAVE_SLIDERS: { name: keyof WaveParams; label: string; title: string; step: number; log?: boolean }[] = [
  {
    name: "wavelength",
    label: "Wavelength (heads)",
    title: "Distance from one crest to the next, in heads",
    step: 0.01,
    log: true,
  },
  { name: "travel_speed", label: "Travel speed (heads/s)", title: "How fast the crests move", step: 0.1 },
  { name: "amplitude", label: "Amplitude", title: "Peak height above and below the offset, as a fraction of travel", step: 0.01 },
  { name: "offset", label: "Offset", title: "The height the wave moves about, as a fraction of travel", step: 0.01 },
  { name: "direction", label: "Direction (°)", title: "Wave only: 0° moves left to right, 90° back to front", step: 1 },
];
const ERROR_MS = 5000;

/**
 * The largest amplitude, up to `amplitude` and on the sliders' 0.01 steps, that keeps offset ± amplitude
 * within [0, 1]. It checks in the same double arithmetic as the server, so the result always passes there.
 */
export function fitAmplitude(amplitude: number, offset: number): number {
  let fitted = Math.min(amplitude, Math.floor(Math.min(offset, 1 - offset) * 100 + 1e-6) / 100);
  while (fitted > 0 && (offset + fitted > 1 || offset - fitted < 0)) {
    fitted = Math.max(0, Math.round(fitted * 100 - 1) / 100);
  }
  return fitted;
}

function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  props: Partial<HTMLElementTagNameMap[K]> = {},
  ...children: (Node | string)[]
): HTMLElementTagNameMap[K] {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

function row(label: string, ...controls: Node[]): HTMLLabelElement {
  return el("label", { className: "row" }, el("span", {}, label), ...controls);
}

/** A complete height in [0, 1], or null for empty, partial or out-of-range input. */
function parseHeight(text: string): number | null {
  if (text.trim() === "") return null;
  const value = Number(text);
  return Number.isFinite(value) && value >= 0 && value <= 1 ? value : null;
}

/** Don't overwrite a control while the user is editing it. */
function setUnlessFocused(input: HTMLInputElement | HTMLSelectElement, value: string): void {
  if (document.activeElement !== input) input.value = value;
}

/**
 * The control panel. Every engine control sends a message and then shows what the server reports
 * back; head spacing and travel only change the view.
 */
export class Controls {
  readonly element: HTMLDivElement;
  private state: StateMessage | null = null;
  private heights: number[] = [];
  private selected: number | null = null;
  private errorTimer = 0;
  private readonly send: (request: ClientRequest) => void;
  private readonly view: GridView;
  private readonly status = el("span", { className: "status" }, "Connecting…");
  private readonly playButton = el("button", { type: "button" }, "Pause");
  private readonly effectSelect = el(
    "select",
    {},
    el("option", { value: "wave" }, "Wave"),
    el("option", { value: "ripple" }, "Ripple"),
    el("option", { value: "manual" }, "Manual"),
  );
  private readonly period = el("p", { className: "hint period" });
  private readonly centerLabel = el("p", { className: "hint" }, "Ripple centre: middle");
  private readonly centerOnSelected = el("button", { type: "button", disabled: true }, "Centre on selected head");
  private readonly centerInMiddle = el("button", { type: "button" }, "Centre in the middle");
  private readonly sliders = new Map<
    keyof WaveParams,
    { input: HTMLInputElement; output: HTMLOutputElement; log: boolean }
  >();
  private readonly rowsInput = el("input", { type: "number", name: "rows", min: "1", step: "1" });
  private readonly colsInput = el("input", { type: "number", name: "cols", min: "1", step: "1" });
  private readonly applyGrid = el("button", { type: "button" }, "Apply");
  private readonly spacingInput = el("input", { type: "number", min: "5", step: "1" });
  private readonly travelInput = el("input", { type: "number", min: "1", step: "1" });
  private readonly pixelLabel = el("span", { className: "hint" }, "Click a head to select it.");
  private readonly pixelSlider = el("input", {
    type: "range",
    name: "pixel-height",
    min: "0",
    max: "1",
    step: "0.01",
    disabled: true,
  });
  private readonly pixelNumber = el("input", {
    type: "number",
    name: "pixel-height",
    min: "0",
    max: "1",
    step: "0.01",
    disabled: true,
  });
  private readonly hardwareState = el("p", { className: "hint hardware-state" });
  private readonly hardwareError = el("p", { className: "error hardware-error" });
  private readonly armButton = el("button", { type: "button" }, "Arm");
  private readonly stopButton = el("button", { type: "button" }, "Stop");
  private readonly disconnectButton = el("button", { type: "button" }, "Disconnect");
  private readonly hardwareButtons = el(
    "div",
    { className: "buttons" },
    this.armButton,
    this.stopButton,
    this.disconnectButton,
  );
  private readonly errorLine = el("p", { className: "error" });

  constructor(parent: HTMLElement, send: (request: ClientRequest) => void, view: GridView, layout: Layout) {
    this.send = send;
    this.view = view;
    this.spacingInput.value = String(layout.spacing);
    this.travelInput.value = String(layout.travel);

    const wave = el("fieldset", {}, el("legend", {}, "Wave and ripple"));
    for (const { name, label, title, step, log = false } of WAVE_SLIDERS) {
      const input = el("input", { type: "range", name, step: String(step), title });
      const output = el("output");
      input.addEventListener("input", () => {
        const value = log ? Number((10 ** Number(input.value)).toPrecision(2)) : Number(input.value);
        const params: Partial<WaveParams> = { [name]: value };
        // Keep offset ± amplitude within the travel by shrinking the amplitude if needed.
        if (this.state && (name === "amplitude" || name === "offset")) {
          const offset = name === "offset" ? value : this.state.params.offset;
          params.amplitude = fitAmplitude(name === "amplitude" ? value : this.state.params.amplitude, offset);
        }
        output.value = String(params[name]);
        this.send(this.travelling(params));
      });
      this.sliders.set(name, { input, output, log });
      wave.append(row(label, input, output));
    }
    this.centerOnSelected.addEventListener("click", () => {
      const cell = this.selectedCell();
      if (cell) this.send({ type: "set_effect", effect: "ripple", params: { center: cell } });
    });
    this.centerInMiddle.addEventListener("click", () =>
      this.send({ type: "set_effect", effect: "ripple", params: { center: null } }),
    );
    wave.append(
      this.period,
      this.centerLabel,
      el("div", { className: "buttons" }, this.centerOnSelected, this.centerInMiddle),
    );

    this.applyGrid.addEventListener("click", () =>
      this.send({ type: "set_grid", rows: Number(this.rowsInput.value), cols: Number(this.colsInput.value) }),
    );
    const grid = el(
      "fieldset",
      {},
      el("legend", {}, "Grid"),
      row("Rows", this.rowsInput),
      row("Columns", this.colsInput),
      this.applyGrid,
      row("Head spacing (mm)", this.spacingInput),
      row("Travel (mm)", this.travelInput),
      el("p", { className: "hint" }, "Spacing and travel are placeholders until the kit is measured."),
    );
    for (const input of [this.spacingInput, this.travelInput]) {
      input.addEventListener("change", () => this.applyLayout());
    }

    const pixel = el(
      "fieldset",
      {},
      el("legend", {}, "Pixel"),
      this.pixelLabel,
      row("Height", this.pixelSlider, this.pixelNumber),
    );
    this.pixelSlider.addEventListener("input", () => this.setSelectedHeight(Number(this.pixelSlider.value)));
    // The number field sends only a committed value (Enter, or leaving the field). Sending on every
    // keystroke would drop the pixel to 0 the moment the field is cleared, since Number("") is 0.
    this.pixelNumber.addEventListener("change", () => {
      const height = parseHeight(this.pixelNumber.value);
      if (height === null) {
        this.pixelNumber.value = this.selectedHeightText();
        return;
      }
      this.setSelectedHeight(height);
    });

    const view3d = el("button", { type: "button" }, "3D view");
    const viewSide = el("button", { type: "button" }, "Side view");
    view3d.addEventListener("click", () => this.view.view3d());
    viewSide.addEventListener("click", () => this.view.viewSide());

    // Armed hardware holds the rest pose until a play, even if the engine is already playing.
    this.playButton.addEventListener("click", () =>
      this.send({ type: this.state?.playing && !this.hardwareArmed() ? "pause" : "play" }),
    );
    this.armButton.addEventListener("click", () => this.send({ type: "hw_arm" }));
    this.stopButton.addEventListener("click", () => this.send({ type: "hw_stop" }));
    this.disconnectButton.addEventListener("click", () => this.send({ type: "hw_disconnect" }));
    const hardware = el(
      "fieldset",
      {},
      el("legend", {}, "Hardware"),
      this.hardwareState,
      this.hardwareButtons,
      this.hardwareError,
    );
    this.effectSelect.addEventListener("change", () => {
      const effect = this.effectSelect.value;
      if (effect === "manual") this.send({ type: "set_effect", effect: "manual" });
      else if (effect === "ripple") this.send({ type: "set_effect", effect: "ripple" });
      else this.send({ type: "set_effect", effect: "wave" });
    });

    this.element = el(
      "div",
      { className: "panel" },
      el("h1", {}, "Kinetic Display"),
      this.status,
      el("div", { className: "buttons" }, this.playButton, this.effectSelect),
      wave,
      grid,
      pixel,
      el("div", { className: "buttons" }, view3d, viewSide),
      hardware,
      this.errorLine,
    );
    parent.append(this.element);
  }

  setConnected(connected: boolean): void {
    this.status.textContent = connected ? "Connected" : "Disconnected, retrying…";
    this.status.classList.toggle("connected", connected);
  }

  showState(state: StateMessage): void {
    this.state = state;
    const armed = this.hardwareArmed();
    this.playButton.textContent = state.playing && !armed ? "Pause" : "Play";
    this.playButton.disabled = state.effect === "manual" && !armed;
    setUnlessFocused(this.effectSelect, state.effect);
    for (const [name, { input, output, log }] of this.sliders) {
      const toSlider = (x: number) => (log ? Math.log10(x) : x);
      const [low, high] = state.limits[name];
      input.min = String(toSlider(low));
      input.max = String(toSlider(high));
      setUnlessFocused(input, String(toSlider(state.params[name])));
      output.value = String(state.params[name]);
    }
    this.sliders.get("direction")!.input.disabled = state.effect === "ripple"; // rings spread every way
    const { wavelength, travel_speed } = state.params;
    this.period.textContent =
      travel_speed > 0 ? `Period: ${(wavelength / travel_speed).toFixed(1)} s` : "Period: stopped";
    const center = state.ripple_center;
    this.centerLabel.textContent = center
      ? `Ripple centre: row ${center.row}, column ${center.col}`
      : "Ripple centre: middle";
    setUnlessFocused(this.rowsInput, String(state.rows));
    setUnlessFocused(this.colsInput, String(state.cols));
    this.showHardware(state);
  }

  private hardwareArmed(): boolean {
    return this.state?.hardware.state === "armed";
  }

  private showHardware(state: StateMessage): void {
    const hw = state.hardware;
    this.hardwareButtons.hidden = !hw.available;
    if (!hw.available) {
      this.hardwareState.textContent = "Not available (simulation only).";
      this.hardwareError.textContent = "";
    } else {
      const progress = hw.state === "arming" ? ` (${hw.armed_channels} of 8 channels on)` : "";
      const simulated = hw.simulated ? ", simulated controller" : "";
      this.hardwareState.textContent = `Hardware: ${hw.state}${progress}${simulated}`;
      this.hardwareError.textContent = hw.error ?? "";
    }
    const oneByEight = state.rows === 1 && state.cols === 8;
    this.armButton.disabled = !(["disconnected", "stopped", "off"].includes(hw.state) && oneByEight);
    this.stopButton.disabled = !["arming", "armed", "running", "paused"].includes(hw.state);
    this.disconnectButton.disabled = ["disconnected", "unavailable"].includes(hw.state);
    // The server refuses set_grid until the hardware is disconnected.
    const gridLocked = !["disconnected", "unavailable"].includes(hw.state);
    this.rowsInput.disabled = this.colsInput.disabled = this.applyGrid.disabled = gridLocked;
  }

  showFrame(frame: FrameMessage): void {
    this.heights = frame.heights;
    this.showSelectedHeight();
  }

  showError(text: string): void {
    // The request was refused, so put the controls back to what the server actually has.
    if (this.state) this.showState(this.state);
    this.errorLine.textContent = text;
    window.clearTimeout(this.errorTimer);
    this.errorTimer = window.setTimeout(() => (this.errorLine.textContent = ""), ERROR_MS);
  }

  /** Select a head by row-major index, or clear the selection with null. */
  select(index: number | null): void {
    this.selected = index;
    this.view.select(index);
    const enabled = index !== null;
    this.pixelSlider.disabled = this.pixelNumber.disabled = this.centerOnSelected.disabled = !enabled;
    this.pixelLabel.textContent = enabled
      ? `Row ${Math.floor(index / this.view.cols)}, column ${index % this.view.cols}`
      : "Click a head to select it.";
    this.showSelectedHeight();
  }

  private selectedHeightText(): string {
    return this.selected === null ? "" : (this.heights[this.selected] ?? 0).toFixed(2);
  }

  private showSelectedHeight(): void {
    if (this.selected === null) return;
    const height = this.selectedHeightText();
    setUnlessFocused(this.pixelSlider, height);
    setUnlessFocused(this.pixelNumber, height);
  }

  private selectedCell(): Cell | null {
    if (this.selected === null) return null;
    const cols = this.view.cols;
    return { row: Math.floor(this.selected / cols), col: this.selected % cols };
  }

  private setSelectedHeight(height: number): void {
    const cell = this.selectedCell();
    if (cell) this.send({ type: "set_pixels", pixels: [{ ...cell, height }] });
  }

  /** set_effect for the running travelling effect; from manual mode, that's the wave. */
  private travelling(params: Partial<WaveParams>): ClientRequest {
    return this.state?.effect === "ripple"
      ? { type: "set_effect", effect: "ripple", params }
      : { type: "set_effect", effect: "wave", params };
  }

  private applyLayout(): void {
    const spacing = Number(this.spacingInput.value);
    const travel = Number(this.travelInput.value);
    if (spacing > 0 && travel > 0) this.view.setLayout({ spacing, travel });
  }
}
