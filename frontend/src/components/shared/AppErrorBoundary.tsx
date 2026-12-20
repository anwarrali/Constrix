import { Component, type ErrorInfo, type ReactNode } from "react";
import { withTranslation, type WithTranslation } from "react-i18next";
import { AlertTriangle, RefreshCw } from "lucide-react";

import { Button } from "../ui/Button";
import { Card } from "../ui/Card";

interface Props extends WithTranslation {
  children: ReactNode;
}
interface State {
  error?: Error;
}

const STALE_RELOAD_KEY = "constrix:stale-chunk-reload";

// After a new deploy the old page asks for page files that no longer exist.
// Reload once to pick up the new version instead of showing an error.
export const reloadForNewVersion = (error: unknown): boolean => {
  const message = String((error as Error)?.message ?? error ?? "");
  if (!/dynamically imported module|Importing a module script failed|error loading dynamically/i.test(message)) return false;
  const last = Number(sessionStorage.getItem(STALE_RELOAD_KEY) ?? 0);
  if (Date.now() - last < 10_000) return false;
  sessionStorage.setItem(STALE_RELOAD_KEY, String(Date.now()));
  window.location.reload();
  return true;
};

class AppErrorBoundaryBase extends Component<Props, State> {
  state: State = {};

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    if (reloadForNewVersion(error)) return;
    console.error("[App] unhandled render failure", error, info.componentStack);
  }

  private reload = () => {
    window.location.reload();
  };

  render() {
    if (!this.state.error) return this.props.children;
    const { t } = this.props;
    return (
      <div className="flex min-h-screen items-center justify-center p-6">
        <Card className="max-w-md border-state-overdue/30">
          <div className="py-8 text-center">
            <AlertTriangle className="mx-auto mb-3 text-state-overdue" />
            <h1 className="font-semibold">{t("errors.generic")}</h1>
            <p className="mx-auto mt-2 max-w-sm text-sm text-muted-foreground">
              {t("errors.appCrashedHint")}
            </p>
            <Button className="mt-4" variant="outline" onClick={this.reload}>
              <RefreshCw size={15} /> {t("common.reload")}
            </Button>
          </div>
        </Card>
      </div>
    );
  }
}

export const AppErrorBoundary = withTranslation()(AppErrorBoundaryBase);
