import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import {
  eventStream,
  type RealtimeEvent,
  type RealtimeState,
} from "../../services/realtime/eventStream";
import { useAuthStore } from "../store/auth.store";

interface RealtimeContextValue {
  state: RealtimeState;
  isConnected: boolean;
  subscribe: (handler: (event: RealtimeEvent) => void) => () => void;
}

const RealtimeContext = createContext<RealtimeContextValue | null>(null);

export const RealtimeProvider = ({ children }: { children: ReactNode }) => {
  const isAuthenticated = useAuthStore((store) => store.isAuthenticated);
  const [state, setState] = useState<RealtimeState>(() => eventStream.getState());

  const subscribersRef = useRef(
    new Set<(event: RealtimeEvent) => void>(),
  );

  useEffect(() => eventStream.onState(setState), []);

  useEffect(() => {
    if (!isAuthenticated) {
      eventStream.stop();
      return;
    }
    eventStream.start();
  }, [isAuthenticated]);

  useEffect(() => {
    const subscribers = subscribersRef.current;
    return eventStream.onEvent((event) => {
      subscribers.forEach((handler) => {
        try {
          handler(event);
        } catch {
        }
      });
    });
  }, []);

  const value = useMemo<RealtimeContextValue>(
    () => ({
      state,
      isConnected: state === "connected",
      subscribe: (handler) => {
        subscribersRef.current.add(handler);
        return () => {
          subscribersRef.current.delete(handler);
        };
      },
    }),
    [state],
  );

  return <RealtimeContext.Provider value={value}>{children}</RealtimeContext.Provider>;
};

export const useRealtime = (): RealtimeContextValue | null => useContext(RealtimeContext);
