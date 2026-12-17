importScripts("https://www.gstatic.com/firebasejs/12.18.0/firebase-app-compat.js");
importScripts("https://www.gstatic.com/firebasejs/12.18.0/firebase-messaging-compat.js");

const params = new URL(self.location).searchParams;
const firebaseConfig = {
  apiKey: params.get("apiKey"),
  authDomain: params.get("authDomain"),
  projectId: params.get("projectId"),
  messagingSenderId: params.get("messagingSenderId"),
  appId: params.get("appId"),
};

const FALLBACK_PATH = "/notifications";

const NOTIFICATION_ICON = "/notification-icon.png";

if (firebaseConfig.projectId && firebaseConfig.messagingSenderId) {
  firebase.initializeApp(firebaseConfig);
  const messaging = firebase.messaging();

  messaging.onBackgroundMessage((payload) => {
    if (payload.notification) return;
    const data = payload.data || {};
    self.registration.showNotification(data.title || "Constrix", {
      body: data.body || "",
      icon: NOTIFICATION_ICON,
      tag: data.collapseKey || data.notificationId || undefined,
      data,
    });
  });
}

const routingData = (notification) => {
  const raw = (notification && notification.data) || {};
  const wrapped = raw.FCM_MSG && raw.FCM_MSG.data;
  return wrapped || raw;
};

self.addEventListener("notificationclick", (event) => {
  event.notification.close();

  const data = routingData(event.notification);
  const path = data.clickPath || data.click_path || FALLBACK_PATH;
  const target = new URL(path, self.location.origin).href;

  event.waitUntil(
    self.clients
      .matchAll({ type: "window", includeUncontrolled: true })
      .then((clientList) => {
        for (const client of clientList) {
          if (client.url.startsWith(self.location.origin) && "focus" in client) {
            client.postMessage({ type: "NOTIFICATION_CLICK", data });
            return client.focus();
          }
        }
        return self.clients.openWindow(target);
      }),
  );
});
