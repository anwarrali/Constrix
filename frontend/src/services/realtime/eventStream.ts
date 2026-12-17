import api from "../api";

export type RealtimeState =
  | "idle"
  | "connecting"
  | "connected"
  | "reconnecting"
  | "offline";

export interface RealtimeEvent {
  id: string;
  type: string;
  ts: string;
  projectId?: string;
  userId?: string;
  entityType?: string;
  entityId?: string;
}

export const RECONNECTED = "REALTIME_RECONNECTED";

type EventHandler = (event: RealtimeEvent) => void;
type StateHandler = (state: RealtimeState) => void;

const BASE_DELAY_MS = 1000;
const MAX_DELAY_MS = 30000;
const JITTER = 0.3;

const HANDSHAKE_EVENT = "connected";

class EventStream {
  private source: EventSource | null = null;
  private state: RealtimeState = "idle";
  private attempts = 0;
  private reconnectTimer: number | null = null;
  private stopped = true;

  private readonly eventHandlers = new Set<EventHandler>();
  private readonly stateHandlers = new Set<StateHandler>();

  getState(): RealtimeState {
    return this.state;
  }

  onEvent(handler: EventHandler): () => void {
    this.eventHandlers.add(handler);
    return () => this.eventHandlers.delete(handler);
  }

  onState(handler: StateHandler): () => void {
    this.stateHandlers.add(handler);
    handler(this.state);
    return () => this.stateHandlers.delete(handler);
  }

  start(): void {
    if (!this.stopped) return;
    this.stopped = false;
    this.attempts = 0;
    window.addEventListener("online", this.handleOnline);
    window.addEventListener("offline", this.handleOffline);
    void this.connect();
  }

  stop(): void {
    this.stopped = true;
    window.removeEventListener("online", this.handleOnline);
    window.removeEventListener("offline", this.handleOffline);
    this.clearTimer();
    this.closeSource();
    this.setState("idle");
  }

  private async connect(): Promise<void> {
    if (this.stopped) return;
    this.closeSource();
    this.setState(this.attempts === 0 ? "connecting" : "reconnecting");

    let ticket: string;
    try {
      ticket = (await api.realtime.ticket()).ticket;
    } catch {
      this.scheduleReconnect();
      return;
    }
    if (this.stopped) return;

    const url = `${realtimeBaseUrl()}/events/stream?ticket=${encodeURIComponent(ticket)}`;
    const source = new EventSource(url);
    this.source = source;

    source.addEventListener(HANDSHAKE_EVENT, () => {
      this.attempts = 0;
      this.setState("connected");
      this.emit({
        id: `reconnect-${Date.now()}`,
        type: RECONNECTED,
        ts: new Date().toISOString(),
      });
    });

    source.onmessage = (message) => this.forward(message.data);
    KNOWN_EVENT_TYPES.forEach((type) => {
      source.addEventListener(type, (message) =>
        this.forward((message as MessageEvent).data),
      );
    });

    source.onerror = () => {
      if (this.stopped) return;
      this.closeSource();
      this.scheduleReconnect();
    };
  }

  private forward(raw: string): void {
    try {
      const event = JSON.parse(raw) as RealtimeEvent;
      if (event?.type) this.emit(event);
    } catch {
    }
  }

  private emit(event: RealtimeEvent): void {
    this.eventHandlers.forEach((handler) => {
      try {
        handler(event);
      } catch {
      }
    });
  }

  private scheduleReconnect(): void {
    if (this.stopped || this.reconnectTimer !== null) return;

    if (typeof navigator !== "undefined" && navigator.onLine === false) {
      this.setState("offline");
      return;
    }

    this.setState("reconnecting");
    const exponential = Math.min(BASE_DELAY_MS * 2 ** this.attempts, MAX_DELAY_MS);
    const jitter = exponential * JITTER * (Math.random() * 2 - 1);
    const delay = Math.max(BASE_DELAY_MS, Math.round(exponential + jitter));
    this.attempts += 1;

    this.reconnectTimer = window.setTimeout(() => {
      this.reconnectTimer = null;
      void this.connect();
    }, delay);
  }

  private handleOnline = (): void => {
    if (this.stopped) return;
    this.clearTimer();
    this.attempts = 0;
    void this.connect();
  };

  private handleOffline = (): void => {
    if (this.stopped) return;
    this.clearTimer();
    this.closeSource();
    this.setState("offline");
  };

  private clearTimer(): void {
    if (this.reconnectTimer !== null) {
      window.clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
  }

  private closeSource(): void {
    if (this.source) {
      this.source.close();
      this.source = null;
    }
  }

  private setState(state: RealtimeState): void {
    if (this.state === state) return;
    this.state = state;
    this.stateHandlers.forEach((handler) => {
      try {
        handler(state);
      } catch {
      }
    });
  }
}

export const KNOWN_EVENT_TYPES = [
  "NOTIFICATION_CREATED",
  "NOTIFICATION_UPDATED",
  "MESSAGE_CREATED",
  "MESSAGE_UPDATED",
  "TASK_CREATED",
  "TASK_UPDATED",
  "ISSUE_CREATED",
  "ISSUE_UPDATED",
] as const;

const realtimeBaseUrl = (): string =>
  (import.meta.env.VITE_API_BASE_URL || "/api/v1").replace(/\/+$/, "");

export const eventStream = new EventStream();
