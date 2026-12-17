import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import toast from "react-hot-toast";

import api from "../services/api";
import {
  getDeviceId,
  getDeviceName,
  isPushConfigured,
  missingPushConfigKeys,
  onForegroundMessage,
  onNotificationClick,
  setupWebPush,
  teardownWebPush,
  type PushUnavailableReason,
} from "../services/push/webPush";
import { useAuthStore } from "../app/store/auth.store";
import { useNotificationStore } from "../app/store/notification.store";
import { useRole } from "./useRole";
import { projectEntityPath, projectModulePath } from "../utils/projectRoutes";
import { ROUTES } from "../utils/constants";

export type WebPushStatus =
  | { state: "idle" }
  | { state: "registering" }
  | { state: "registered" }
  | { state: "unavailable"; reason: PushUnavailableReason };

export const useWebPush = () => {
  const navigate = useNavigate();
  const { hasCapability } = useRole();
  const isAuthenticated = useAuthStore((state) => state.isAuthenticated);
  const setUnreadCount = useNotificationStore((state) => state.setUnreadCount);
  const [status, setStatus] = useState<WebPushStatus>({ state: "idle" });

  const registeredRef = useRef(false);

  const resolvePath = useCallback(
    (data: Record<string, string>) => {
      const projectId = data.projectId;
      const entityType = data.entityType || (data.taskId ? "TASK" : undefined);
      const entityId = data.entityId || data.taskId;
      if (!projectId) return ROUTES.NOTIFICATIONS;
      return entityType
        ? projectEntityPath(projectId, entityType, entityId || "", hasCapability)
        : projectModulePath(projectId, "activity", hasCapability);
    },
    [hasCapability],
  );

  const refreshUnreadCount = useCallback(async () => {
    try {
      const { count } = await api.notifications.getUnreadCount();
      setUnreadCount(count);
    } catch {
    }
  }, [setUnreadCount]);

  useEffect(() => {
    if (!isAuthenticated || registeredRef.current) return;
    if (!isPushConfigured()) {
      console.info(
        "[push] Web push is not configured, so no permission will be requested. " +
          `Missing build-time values: ${missingPushConfigKeys().join(", ")}. ` +
          "These are Vite build args — see frontend/Dockerfile and docs/NOTIFICATIONS.md.",
      );
      setStatus({ state: "unavailable", reason: "not-configured" });
      return;
    }

    let cancelled = false;
    registeredRef.current = true;
    setStatus({ state: "registering" });

    void (async () => {
      const result = await setupWebPush();
      if (cancelled) return;
      if (!result.ok) {
        registeredRef.current = false;
        setStatus({ state: "unavailable", reason: result.reason });
        return;
      }
      try {
        await api.notifications.registerDevice({
          token: result.token,
          platform: "web",
          deviceId: getDeviceId(),
          deviceName: getDeviceName(),
        });
        if (!cancelled) setStatus({ state: "registered" });
      } catch {
        registeredRef.current = false;
        if (!cancelled) setStatus({ state: "unavailable", reason: "registration-failed" });
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [isAuthenticated]);

  useEffect(() => {
    if (isAuthenticated) return;
    registeredRef.current = false;
    setStatus({ state: "idle" });
  }, [isAuthenticated]);

  useEffect(() => {
    if (!isAuthenticated) return;
    return onForegroundMessage((payload) => {
      void refreshUnreadCount();
      const data = (payload.data || {}) as Record<string, string>;
      const title = payload.notification?.title || data.title;
      const body = payload.notification?.body || data.body;
      if (!title) return;
      toast(
        (instance) => (
          <button
            type="button"
            className="text-start"
            onClick={() => {
              toast.dismiss(instance.id);
              navigate(resolvePath(data));
            }}
          >
            <span className="block text-sm font-semibold">{title}</span>
            {body ? <span className="block text-xs text-muted-foreground">{body}</span> : null}
          </button>
        ),
        { duration: 6000, ariaProps: { role: "status", "aria-live": "polite" } },
      );
    });
  }, [isAuthenticated, navigate, refreshUnreadCount, resolvePath]);

  useEffect(() => {
    if (!isAuthenticated) return;
    return onNotificationClick((data) => {
      void refreshUnreadCount();
      navigate(resolvePath(data));
    });
  }, [isAuthenticated, navigate, refreshUnreadCount, resolvePath]);

  const unregister = useCallback(async () => {
    try {
      await api.notifications.unregisterDevice({ deviceId: getDeviceId() });
    } catch {
    }
    await teardownWebPush();
    registeredRef.current = false;
  }, []);

  return { status, unregister };
};
