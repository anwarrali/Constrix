import { Toaster } from "react-hot-toast";

import { useTheme } from "../../hooks/useTheme";

export const ToastHost = () => {
  const { isRTL } = useTheme();

  return (
    <Toaster
      position={isRTL ? "top-left" : "top-right"}
      gutter={10}
      toastOptions={{
        duration: 4000,
        error: { duration: 6000 },
        style: {
          background: "hsl(var(--card))",
          color: "hsl(var(--card-foreground))",
          border: "1px solid hsl(var(--border))",
          borderRadius: "0.75rem",
          padding: "0.75rem 1rem",
          fontSize: "0.875rem",
          maxWidth: "min(28rem, calc(100vw - 2rem))",
          boxShadow: "0 10px 30px -12px rgb(0 0 0 / 0.35)",
        },
      }}
    />
  );
};
