import { ThemeProvider } from "./app/providers/ThemeProvider";
import { QueryProvider } from "./app/providers/QueryProvider";
import { AuthProvider } from "./app/providers/AuthProvider";
import { RealtimeProvider } from "./app/providers/RealtimeProvider";
import { Router } from "./app/router";
import { ToastHost } from "./components/shared/ToastHost";
import { AppErrorBoundary } from "./components/shared/AppErrorBoundary";

const App = () => {
  return (
    <ThemeProvider>
      <QueryProvider>
        <AuthProvider>
          <RealtimeProvider>
            <AppErrorBoundary>
              <Router />
            </AppErrorBoundary>
            <ToastHost />
          </RealtimeProvider>
        </AuthProvider>
      </QueryProvider>
    </ThemeProvider>
  );
};

export default App;
