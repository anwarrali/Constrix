import { useEffect, useRef } from "react";

import { useRealtime } from "../app/providers/RealtimeProvider";
import { RECONNECTED, type RealtimeEvent } from "../services/realtime/eventStream";

interface Options {
  projectId?: string;
  skipOnReconnect?: boolean;
  debounceMs?: number;
}

export const useRealtimeRefresh = (
  eventTypes: readonly string[],
  onChange: (event: RealtimeEvent) => void | Promise<void>,
  options: Options = {},
): void => {
  const realtime = useRealtime();
  const { projectId, skipOnReconnect = false, debounceMs = 250 } = options;

  const handlerRef = useRef(onChange);
  handlerRef.current = onChange;

  const typesRef = useRef<readonly string[]>(eventTypes);
  typesRef.current = eventTypes;

  useEffect(() => {
    if (!realtime) return;

    let timer: number | null = null;
    let pending: RealtimeEvent | null = null;

    const flush = () => {
      timer = null;
      const event = pending;
      pending = null;
      if (event) void handlerRef.current(event);
    };

    const unsubscribe = realtime.subscribe((event) => {
      const isReconnect = event.type === RECONNECTED;
      if (isReconnect && skipOnReconnect) return;
      if (!isReconnect && !typesRef.current.includes(event.type)) return;
      if (!isReconnect && projectId && event.projectId && event.projectId !== projectId) return;

      pending = event;
      if (timer === null) timer = window.setTimeout(flush, debounceMs);
    });

    return () => {
      unsubscribe();
      if (timer !== null) window.clearTimeout(timer);
    };
  }, [realtime, projectId, skipOnReconnect, debounceMs]);
};
