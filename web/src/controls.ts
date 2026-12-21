import type { GridView, Layout } from "./gridView";
import type { ClientRequest, FrameMessage, StateMessage, WaveParams } from "./protocol";

// The period spans 0.1–600 s, so its slider is logarithmic; otherwise everything useful would sit in
// the first few pixels.
const WAVE_SLIDERS: { name: keyof WaveParams; label: string; title: string; step: number; log?: boolean }[] = [
  { name: "speed", label: "Speed", title: "Playback speed; negative runs the wave backwards", step: 0.1 },
  { name: "period", label: "Period (s)", title: "Seconds per wave cycle at speed 1", step: 0.01, log: true },
  { name: "amplitude", label: "Amplitude", title: "Peak-to-peak height, as a fraction of travel", step: 0.01 },
  { name: "cycles_x", label: "Cycles across", title: "Wave cycles across the columns", step: 0.1 },
  { name: "cycles_y", label: "Cycles down", title: "Wave cycles down the rows", step: 0.1 },
];
const ERROR_MS = 5000;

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
    el("option", { value: "manual" }, "Manual"),
  );
  private readonly sliders = new Map<
    keyof WaveParams,
    { input: HTMLInputElement; output: HTMLOutputElement; log: boolean }
  >();
  private readonly rowsInput = el("input", { type: "number", min: "1", step: "1" });
  private readonly colsInput = el("input", { type: "number", min: "1", step: "1" });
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
  private readonly hardware = el("p", { className: "hint" });
  private readonly errorLine = el("p", { className: "error" });

  constructor(parent: HTMLElement, send: (request: ClientRequest) => void, view: GridView, layout: Layout) {
    this.send = send;
    this.view = view;
    this.spacingInput.value = String(layout.spacing);
    this.travelInput.value = String(layout.travel);

    const wave = el("fieldset", {}, el("legend", {}, "Wave"));
    for (const { name, label, title, step, log = false } of WAVE_SLIDERS) {
      const input = el("input", { type: "range", step: String(step), title });
      const output = el("output");
      input.addEventListener("input", () => {
        const value = log ? Number((10 ** Number(input.value)).toPrecision(2)) : Number(input.value);
        output.value = String(value);
        this.send({ type: "set_effect", effect: "wave", params: { [name]: value } });
      });
      this.sliders.set(name, { input, output, log });
      wave.append(row(label, input, output));
    }

    const applyGrid = el("button", { type: "button" }, "Apply");
    applyGrid.addEventListener("click", () =>
      this.send({ type: "set_grid", rows: Number(this.rowsInput.value), cols: Number(this.colsInput.value) }),
    );
    const grid = el(
      "fieldset",
      {},
      el("legend", {}, "Grid"),
      row("Rows", this.rowsInput),
      row("Columns", this.colsInput),
      applyGrid,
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

    this.playButton.addEventListener("click", () => this.send({ type: this.state?.playing ? "pause" : "play" }));
    this.effectSelect.addEventListener("change", () =>
      this.send(
        this.effectSelect.value === "manual"
          ? { type: "set_effect", effect: "manual" }
          : { type: "set_effect", effect: "wave" },
      ),
    );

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
      this.hardware,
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
    this.playButton.textContent = state.playing ? "Pause" : "Play";
    this.playButton.disabled = state.effect === "manual";
    setUnlessFocused(this.effectSelect, state.effect);
    for (const [name, { input, output, log }] of this.sliders) {
      const toSlider = (x: number) => (log ? Math.log10(x) : x);
      const [low, high] = state.limits[name];
      input.min = String(toSlider(low));
      input.max = String(toSlider(high));
      setUnlessFocused(input, String(toSlider(state.params[name])));
      output.value = String(state.params[name]);
    }
    setUnlessFocused(this.rowsInput, String(state.rows));
    setUnlessFocused(this.colsInput, String(state.cols));
    this.hardware.textContent =
      state.hardware === "unavailable" ? "Hardware output: not available (simulation only)." : `Hardware: ${state.hardware}`;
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
    this.pixelSlider.disabled = this.pixelNumber.disabled = !enabled;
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

  private setSelectedHeight(height: number): void {
    if (this.selected === null) return;
    const cols = this.view.cols;
    this.send({
      type: "set_pixels",
      pixels: [{ row: Math.floor(this.selected / cols), col: this.selected % cols, height }],
    });
  }

  private applyLayout(): void {
    const spacing = Number(this.spacingInput.value);
    const travel = Number(this.travelInput.value);
    if (spacing > 0 && travel > 0) this.view.setLayout({ spacing, travel });
  }
}
