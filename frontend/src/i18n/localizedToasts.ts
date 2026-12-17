import toast from "react-hot-toast";
import i18n from "./index";
import { localizeServerText } from "./serverText";

type ToastFn = (message: unknown, options?: unknown) => string;

const localized = (fn: ToastFn): ToastFn => (message, options) =>
  fn(typeof message === "string" ? localizeServerText(message, i18n.language || "en") : message, options);

const target = toast as unknown as Record<"success" | "error" | "loading", ToastFn>;
for (const kind of ["success", "error", "loading"] as const) {
  target[kind] = localized(target[kind].bind(toast));
}
