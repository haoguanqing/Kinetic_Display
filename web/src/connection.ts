import { PROTOCOL_VERSION, type ClientRequest, type ServerMessage } from "./protocol";

const RETRY_MS = 1000;

/** WebSocket to the simulator server that reconnects after a drop. */
export class Connection {
  private socket: WebSocket | null = null;
  private readonly url: string;
  private readonly onMessage: (message: ServerMessage) => void;
  private readonly onStatus: (connected: boolean) => void;

  constructor(url: string, onMessage: (message: ServerMessage) => void, onStatus: (connected: boolean) => void) {
    this.url = url;
    this.onMessage = onMessage;
    this.onStatus = onStatus;
    this.open();
  }

  send(request: ClientRequest): void {
    if (this.socket?.readyState === WebSocket.OPEN) {
      this.socket.send(JSON.stringify({ ...request, v: PROTOCOL_VERSION }));
    }
  }

  private open(): void {
    const socket = new WebSocket(this.url);
    this.socket = socket;
    socket.onopen = () => this.onStatus(true);
    socket.onmessage = (event) => this.onMessage(JSON.parse(event.data as string) as ServerMessage);
    socket.onclose = () => {
      this.onStatus(false);
      setTimeout(() => this.open(), RETRY_MS);
    };
  }
}
