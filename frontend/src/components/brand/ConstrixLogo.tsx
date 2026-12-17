import { useTranslation } from "react-i18next";

type MarkProps = {
  size?: number;
  frameClassName?: string;
  tailClassName?: string;
  className?: string;
};

export const ConstrixMark = ({
  size = 32,
  frameClassName = "text-brand-ink",
  tailClassName = "text-brand-accent",
  className = "",
}: MarkProps) => (
  <svg
    width={size}
    height={size}
    viewBox="0 0 32 32"
    fill="none"
    role="img"
    aria-label="Constrix"
    className={`shrink-0 ${className}`}
  >
    <path
      d="M10.5 2.6 H17.5 L24.4 9.5 V16.5 L17.5 23.4 H10.5 L3.6 16.5 V9.5 Z"
      className={frameClassName}
      stroke="currentColor"
      strokeWidth="3"
      strokeLinejoin="round"
    />

    <g className={tailClassName} stroke="currentColor" strokeLinecap="round">
      <path d="M21.7 20.7 L23.1 22.1" strokeWidth="3" />
      <circle cx="25.1" cy="24.1" r="1.85" strokeWidth="1.6" />
      <path d="M27.1 26.1 L27.9 26.9" strokeWidth="3" />
      <circle cx="29" cy="28" r="2.6" fill="currentColor" stroke="none" />
    </g>
  </svg>
);

type WordmarkProps = {
  size?: number;
  className?: string;
};

export const ConstrixWordmark = ({
  size = 20,
  className = "",
}: WordmarkProps) => (
  <span
    className={`font-semibold leading-none tracking-heading ${className}`}
    style={{ fontSize: size, fontFamily: "Inter, system-ui, sans-serif" }}
  >
    <span className="text-brand-ink">Constr</span>
    <span className="text-brand-accent">ix</span>
  </span>
);

type LockupProps = {
  variant?: "full" | "compact" | "symbol";
  size?: number;
  inverted?: boolean;
  className?: string;
};

export const ConstrixLogo = ({
  variant = "compact",
  size = 28,
  inverted = false,
  className = "",
}: LockupProps) => {
  const { t } = useTranslation();
  const frame = inverted ? "text-white" : "text-brand-ink";
  const word = inverted ? "text-white" : "text-brand-ink";

  if (variant === "symbol") {
    return (
      <ConstrixMark size={size} frameClassName={frame} className={className} />
    );
  }

  return (
    <span className={`inline-flex items-center gap-2.5 ${className}`}>
      <ConstrixMark size={size} frameClassName={frame} />
      <span className="flex flex-col justify-center">
        <span
          className="font-semibold leading-none tracking-heading"
          style={{ fontSize: size * 0.66 }}
        >
          <span className={word}>Constr</span>
          <span className="text-brand-accent">ix</span>
        </span>
        {variant === "full" && (
          <span
            className={`mt-1.5 whitespace-nowrap font-semibold uppercase leading-none ${
              inverted ? "text-white/55" : "text-muted-foreground"
            }`}
            style={{
              fontSize: Math.max(8, size * 0.245),
              letterSpacing: "0.14em",
            }}
          >
            {t("brand.descriptor", {
              defaultValue: "Smart Construction Management",
            })}
          </span>
        )}
      </span>
    </span>
  );
};
