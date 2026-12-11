const RECONNECT_MIN_MS = 250;
const RECONNECT_MAX_MS = 5000;

function newRequestId() {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID();
  return `req-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export class GameSocket {
  constructor(role, slot = null, handlers = {}) {
    this.role = role;
    this.slot = slot;
    this.handlers = handlers;
    this.ws = null;
    this.lastVersion = -1;
    this.reconnectDelay = RECONNECT_MIN_MS;
    this.heartbeat = null;
    this.closedByUser = false;
  }

  connect() {
    if (this.ws && (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)) {
      return;
    }
    const protocol = location.protocol === "https:" ? "wss:" : "ws:";
    const slot = this.slot === null ? "" : `&slot=${encodeURIComponent(this.slot)}`;
    const url = `${protocol}//${location.host}/ws?role=${encodeURIComponent(this.role)}${slot}`;
    this.ws = new WebSocket(url);

    this.ws.addEventListener("open", () => {
      this.reconnectDelay = RECONNECT_MIN_MS;
      this.emitStatus(true);
      this.startHeartbeat();
    });

    this.ws.addEventListener("message", (event) => {
      let message;
      try {
        message = JSON.parse(event.data);
      } catch {
        return;
      }
      if (message.type === "snapshot") {
        if (typeof message.version === "number" && message.version < this.lastVersion) return;
        if (typeof message.version === "number") {
          this.lastVersion = Math.max(this.lastVersion, message.version);
        }
        this.handlers.onSnapshot?.(message);
      } else if (message.type === "ack") {
        this.handlers.onAck?.(message);
      } else if (message.type === "error") {
        this.handlers.onError?.(message);
      }
    });

    this.ws.addEventListener("close", () => {
      this.emitStatus(false);
      this.stopHeartbeat();
      if (!this.closedByUser) this.scheduleReconnect();
    });

    this.ws.addEventListener("error", () => {
      this.emitStatus(false);
    });
  }

  scheduleReconnect() {
    setTimeout(() => this.connect(), this.reconnectDelay);
    this.reconnectDelay = Math.min(this.reconnectDelay * 2, RECONNECT_MAX_MS);
  }

  startHeartbeat() {
    this.stopHeartbeat();
    this.heartbeat = setInterval(() => {
      if (this.ws?.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({ type: "ping" }));
      }
    }, 15000);
  }

  stopHeartbeat() {
    if (this.heartbeat !== null) {
      clearInterval(this.heartbeat);
      this.heartbeat = null;
    }
  }

  sendCommand(name, args = {}) {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) return null;
    const id = newRequestId();
    this.ws.send(JSON.stringify({ type: "command", id, name, args }));
    return id;
  }

  emitStatus(connected) {
    this.handlers.onStatus?.(connected);
  }

  close() {
    this.closedByUser = true;
    this.stopHeartbeat();
    this.ws?.close();
  }
}

export default GameSocket;
