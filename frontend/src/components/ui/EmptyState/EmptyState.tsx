import type { ElementType, ReactNode } from "react";
import { Inbox } from "lucide-react";

interface EmptyStateProps {
  title: ReactNode;
  description?: ReactNode;
  icon?: ElementType;
  action?: ReactNode;
  className?: string;
}

export const EmptyState = ({ title, description, icon: Icon = Inbox, action, className = "" }: EmptyStateProps) => (
  <div className={`empty-state ${className}`}>
    <Icon size={22} strokeWidth={1.5} className="empty-state-icon" aria-hidden />
    <p className="empty-state-title">{title}</p>
    {description && <p className="empty-state-description">{description}</p>}
    {action && <div className="mt-4">{action}</div>}
  </div>
);
