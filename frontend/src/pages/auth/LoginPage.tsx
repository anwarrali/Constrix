import { useState } from "react";
import { errorMessage } from "../../utils/errorMessage";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, Eye, EyeOff } from "lucide-react";

import { Button } from "../../components/ui/Button";
import { Input } from "../../components/ui/Input";
import { useAuth } from "../../hooks/useAuth";
import { ROUTES } from "../../utils/constants";
import { ConstrixLogo } from "../../components/brand/ConstrixLogo";

type LoginFailure = { response?: { status?: number; headers?: Record<string, unknown> } };

const loginErrorText = (err: unknown, t: (key: string, options?: Record<string, unknown>) => string) => {
  const response = (err as LoginFailure)?.response;
  if (!response) return t("auth.serverUnreachable");
  if (response.status === 401) return t("auth.invalidCredentials");
  if (response.status === 429) {
    const seconds = Number(response.headers?.["retry-after"]);
    const minutes = Number.isFinite(seconds) && seconds > 0 ? Math.ceil(seconds / 60) : 15;
    return t("auth.tooManyAttempts", { count: minutes });
  }
  return errorMessage(err, t("auth.invalidCredentials"));
};

export const LoginPage = () => {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { login, isLoading } = useAuth();
  const [identity, setIdentity] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    if (!identity.trim() || !password) {
      setError(t("validation.required"));
      return;
    }
    try {
      const user = await login({ email: identity.trim(), password });
      navigate(
        user.mustChangePassword ? ROUTES.CHANGE_PASSWORD : ROUTES.DASHBOARD,
        { replace: true },
      );
    } catch (err: unknown) {
      setError(loginErrorText(err, t));
    }
  };

  return (
    <div className="animate-rise-in">
      <div className="mb-7 flex justify-center">
        <Link
          to={ROUTES.HOME}
          aria-label={t("auth.backToHome", {
            defaultValue: "Constrix — back to home",
          })}
          title={t("auth.backToHome", {
            defaultValue: "Constrix — back to home",
          })}
          className="rounded-control transition-opacity hover:opacity-80"
        >
          <ConstrixLogo variant="full" size={38} />
        </Link>
      </div>

      <div className="text-center">
        <h1 className="text-[1.6rem] font-semibold">{t("auth.loginTitle")}</h1>
        <p className="mt-1.5 text-sm text-muted-foreground">
          {t("authAside.credentialsHint")}
        </p>
      </div>

      <div className="panel relative mt-7 p-6 shadow-lift">
        <span
          aria-hidden
          className="pointer-events-none absolute -top-px -start-px h-3 w-3 rounded-ss-panel border-s-2 border-t-2 border-accent/70"
        />
        <span
          aria-hidden
          className="pointer-events-none absolute -bottom-px -end-px h-3 w-3 rounded-ee-panel border-b-2 border-e-2 border-accent/70"
        />

        {error && (
          <div
            role="alert"
            className="mb-5 rounded-control border border-destructive/25 bg-destructive/[0.07] px-3.5 py-2.5 text-sm text-destructive"
          >
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <Input
            id="identity"
            label={t("auth.email")}
            placeholder="admin or name@company.com"
            value={identity}
            onChange={(event) => setIdentity(event.target.value)}
            autoComplete="username"
            required
          />
          <Input
            id="password"
            type={showPassword ? "text" : "password"}
            label={t("auth.password")}
            placeholder={t("auth.password")}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="current-password"
            rightElement={
              <button
                type="button"
                onClick={() => setShowPassword((value) => !value)}
                className="text-muted-foreground transition-colors hover:text-foreground"
                aria-label={t("auth.password")}
              >
                {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            }
            required
          />

          <div className="flex justify-end">
            <Link
              to={ROUTES.FORGOT_PASSWORD}
              className="text-xs font-medium text-muted-foreground transition-colors hover:text-primary"
            >
              {t("auth.forgotPassword")}
            </Link>
          </div>

          <Button
            id="login-submit-btn"
            type="submit"
            fullWidth
            isLoading={isLoading}
            className="h-11"
          >
            {t("auth.login")} <ArrowRight size={16} className="rtl-flip" />
          </Button>
        </form>
      </div>

      <p className="mt-5 text-center text-xs text-muted-foreground">
        {t("authAside.managedByAdmin")}
      </p>
    </div>
  );
};
