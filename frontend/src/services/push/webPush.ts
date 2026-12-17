import { deleteToken, getMessaging, getToken, isSupported, onMessage } from "firebase/messaging";
import { initializeApp, type FirebaseApp } from "firebase/app";
import type { Messaging, MessagePayload } from "firebase/messaging";

export type PushUnavailableReason =
  | "not-configured"
  | "unsupported"
  | "permission-denied"
  | "permission-dismissed"
  | "registration-failed";

export type PushSetupResult =
  | { ok: true; token: string }
  | { ok: false; reason: PushUnavailableReason; detail?: string };

const firebaseConfig = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY,
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN,
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID,
  messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID,
  appId: import.meta.env.VITE_FIREBASE_APP_ID,
};

const vapidKey = import.meta.env.VITE_FIREBASE_VAPID_KEY;

export const isPushConfigured = () =>
  Boolean(firebaseConfig.projectId && firebaseConfig.messagingSenderId && vapidKey);

export const missingPushConfigKeys = (): string[] =>
  [
    ["VITE_FIREBASE_PROJECT_ID", firebaseConfig.projectId],
    ["VITE_FIREBASE_MESSAGING_SENDER_ID", firebaseConfig.messagingSenderId],
    ["VITE_FIREBASE_API_KEY", firebaseConfig.apiKey],
    ["VITE_FIREBASE_APP_ID", firebaseConfig.appId],
    ["VITE_FIREBASE_VAPID_KEY", vapidKey],
  ]
    .filter(([, value]) => !value)
    .map(([name]) => name as string);

let app: FirebaseApp | null = null;
let messaging: Messaging | null = null;

const getMessagingInstance = async (): Promise<Messaging | null> => {
  if (!isPushConfigured()) return null;
  if (!(await isSupported())) return null;
  if (!app) app = initializeApp(firebaseConfig);
  if (!messaging) messaging = getMessaging(app);
  return messaging;
};

const DEVICE_ID_KEY = "scp_push_device_id";

export const getDeviceId = (): string => {
  let id = localStorage.getItem(DEVICE_ID_KEY);
  if (!id) {
    id = crypto.randomUUID();
    localStorage.setItem(DEVICE_ID_KEY, id);
  }
  return id;
};

export const getDeviceName = (): string => {
  const agent = navigator.userAgent;
  const browser =
    /Edg\//.test(agent) ? "Edge"
    : /OPR\//.test(agent) ? "Opera"
    : /Chrome\//.test(agent) ? "Chrome"
    : /Safari\//.test(agent) ? "Safari"
    : /Firefox\//.test(agent) ? "Firefox"
    : "Browser";
  const platform =
    /Windows/.test(agent) ? "Windows"
    : /Android/.test(agent) ? "Android"
    : /iPhone|iPad/.test(agent) ? "iOS"
    : /Mac OS X/.test(agent) ? "macOS"
    : /Linux/.test(agent) ? "Linux"
    : "";
  return platform ? `${browser} on ${platform}` : browser;
};

const registerServiceWorker = async (): Promise<ServiceWorkerRegistration> => {
  const params = new URLSearchParams({
    apiKey: firebaseConfig.apiKey ?? "",
    authDomain: firebaseConfig.authDomain ?? "",
    projectId: firebaseConfig.projectId ?? "",
    messagingSenderId: firebaseConfig.messagingSenderId ?? "",
    appId: firebaseConfig.appId ?? "",
  });
  return navigator.serviceWorker.register(`/firebase-messaging-sw.js?${params.toString()}`, {
    scope: "/",
  });
};

export const setupWebPush = async (): Promise<PushSetupResult> => {
  if (!isPushConfigured()) return { ok: false, reason: "not-configured" };
  if (!("Notification" in window) || !("serviceWorker" in navigator)) {
    return { ok: false, reason: "unsupported" };
  }

  const instance = await getMessagingInstance();
  if (!instance) return { ok: false, reason: "unsupported" };

  const permission =
    Notification.permission === "default"
      ? await Notification.requestPermission()
      : Notification.permission;

  if (permission === "denied") return { ok: false, reason: "permission-denied" };
  if (permission !== "granted") return { ok: false, reason: "permission-dismissed" };

  try {
    const serviceWorkerRegistration = await registerServiceWorker();
    const token = await getToken(instance, { vapidKey, serviceWorkerRegistration });
    if (!token) return { ok: false, reason: "registration-failed" };
    return { ok: true, token };
  } catch (error) {
    return {
      ok: false,
      reason: "registration-failed",
      detail: error instanceof Error ? error.message : String(error),
    };
  }
};

export const onForegroundMessage = (handler: (payload: MessagePayload) => void) => {
  let unsubscribe: (() => void) | undefined;
  let cancelled = false;

  void getMessagingInstance().then((instance) => {
    if (!instance || cancelled) return;
    unsubscribe = onMessage(instance, handler);
  });

  return () => {
    cancelled = true;
    unsubscribe?.();
  };
};

export const onNotificationClick = (handler: (data: Record<string, string>) => void) => {
  if (!("serviceWorker" in navigator)) return () => {};
  const listener = (event: MessageEvent) => {
    if (event.data?.type === "NOTIFICATION_CLICK") handler(event.data.data || {});
  };
  navigator.serviceWorker.addEventListener("message", listener);
  return () => navigator.serviceWorker.removeEventListener("message", listener);
};

export const teardownWebPush = async (): Promise<void> => {
  try {
    const instance = await getMessagingInstance();
    if (instance) await deleteToken(instance);
  } catch {
  }
};
