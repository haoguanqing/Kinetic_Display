import "./style.css";
import { Connection } from "./connection";
import { Controls } from "./controls";
import { GridView, type Layout } from "./gridView";
import { PROTOCOL_VERSION, type ServerMessage } from "./protocol";

const DEFAULT_LAYOUT: Layout = { spacing: 30, travel: 20 };
const CLICK_SLOP_PX = 5; // farther than this between press and release is an orbit drag, not a click

const view = new GridView(document.body, DEFAULT_LAYOUT);
const controls = new Controls(document.body, (request) => connection.send(request), view, DEFAULT_LAYOUT);
view.setLeftInset(controls.element.getBoundingClientRect().right);

function onMessage(message: ServerMessage): void {
  if (message.v !== PROTOCOL_VERSION) {
    // The page and the server come from different versions, e.g. the server was updated while the page
    // stayed open. Their messages don't match, so show nothing rather than misread them.
    controls.showError("This page doesn't match the server's version. Reload the page.");
    return;
  }
  switch (message.type) {
    case "frame":
      if (message.rows !== view.rows || message.cols !== view.cols) {
        view.setGrid(message.rows, message.cols);
        controls.select(null);
      }
      view.setHeights(message.heights);
      controls.showFrame(message);
      break;
    case "state":
      controls.showState(message);
      break;
    case "error":
      controls.showError(message.message);
      break;
  }
}

const wsUrl = `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`;
const connection = new Connection(wsUrl, onMessage, (connected) => controls.setConnected(connected));

let pressedAt: { x: number; y: number } | null = null;
view.canvas.addEventListener("pointerdown", (event) => (pressedAt = { x: event.clientX, y: event.clientY }));
view.canvas.addEventListener("pointerup", (event) => {
  if (pressedAt && Math.hypot(event.clientX - pressedAt.x, event.clientY - pressedAt.y) < CLICK_SLOP_PX) {
    controls.select(view.pick(event.clientX, event.clientY));
  }
  pressedAt = null;
});
