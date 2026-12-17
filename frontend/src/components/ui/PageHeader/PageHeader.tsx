import type { ReactNode } from "react";

interface PageHeaderProps {
  title: ReactNode;
  context?: ReactNode;
  description?: ReactNode;
  meta?: { label: ReactNode; value: ReactNode }[];
  actions?: ReactNode;
  className?: string;
}

export const PageHeader = ({ title, context, description, meta, actions, className = "" }: PageHeaderProps) => (
  <header className={`page-header ${className}`}>
    <div className="min-w-0">
      {context && <p className="page-kicker">{context}</p>}
      <h1 className="page-title">{title}</h1>
      {description && <p className="page-intro">{description}</p>}
      {meta && meta.length > 0 && (
        <dl className="title-block-meta">
          {meta.map((item, index) => (
            <div key={index} className="flex items-baseline gap-2">
              <dt>{item.label}</dt>
              <dd>{item.value}</dd>
            </div>
          ))}
        </dl>
      )}
    </div>
    {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
  </header>
);
