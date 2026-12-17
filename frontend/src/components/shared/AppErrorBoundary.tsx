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

class AppErrorBoundaryBase extends Component<Props, State> {
  state: State = {};

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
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
