import type { ReactNode, HTMLAttributes } from "react";

interface CardProps extends HTMLAttributes<HTMLDivElement> {
  children: ReactNode;
  header?: ReactNode;
  footer?: ReactNode;
  isHoverable?: boolean;
  padding?: "none" | "sm" | "md" | "lg";
}

const paddingClasses = {
  none: "p-0",
  sm: "p-3",
  md: "",
  lg: "p-6",
};

const sectionPadding = {
  none: "",
  sm: "p-3",
  md: "p-4",
  lg: "p-6",
};

export const Card = ({
  children,
  header,
  footer,
  isHoverable = false,
  padding = "md",
  className = "",
  ...props
}: CardProps) => {
  const base = isHoverable ? "card-hover" : "card";
  if (!header && !footer) {
    return (
      <div className={`${base} ${paddingClasses[padding]} ${className}`} {...props}>
        {children}
      </div>
    );
  }
  return (
    <div className={`${base} p-0 ${className}`} {...props}>
      {header && <div className="panel-head">{header}</div>}
      <div className={sectionPadding[padding]}>{children}</div>
      {footer && <div className="border-t px-4 py-3">{footer}</div>}
    </div>
  );
};
