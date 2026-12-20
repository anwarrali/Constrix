import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import "./styles/globals.css";
import "./i18n";
import "./i18n/localizedToasts";
import { reloadForNewVersion } from "./components/shared/AppErrorBoundary";

window.addEventListener("vite:preloadError", (event) => {
  if (reloadForNewVersion((event as Event & { payload?: unknown }).payload)) event.preventDefault();
});

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
