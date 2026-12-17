import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";

import api from "../../../services/api";
import { Loader } from "../../../components/ui/Loader";
import { useRole } from "../../../hooks/useRole";
import { useNotificationStore } from "../../../app/store/notification.store";
import { projectEntityPath, projectModulePath } from "../../../utils/projectRoutes";
import { ROUTES } from "../../../utils/constants";

export const NotificationRedirectPage = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { t } = useTranslation();
  const { hasCapability } = useRole();
  const markAsRead = useNotificationStore((state) => state.markAsRead);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!id) {
      navigate(ROUTES.NOTIFICATIONS, { replace: true });
      return;
    }

    let cancelled = false;

    void (async () => {
      try {
        const notification = await api.notifications.getById(id);
        if (cancelled) return;

        void api.notifications.markRead(id).then(() => markAsRead(id)).catch(() => {});

        const projectId = notification.projectId;
        const entityType =
          notification.relatedEntityType || (notification.taskId ? "TASK" : undefined);
        const entityId = notification.relatedEntityId || notification.taskId;

        if (!projectId) {
          navigate(notification.actionUrl || ROUTES.NOTIFICATIONS, { replace: true });
        } else if (entityType) {
          navigate(projectEntityPath(projectId, entityType, entityId || "", hasCapability), {
            replace: true,
          });
        } else {
          navigate(projectModulePath(projectId, "activity", hasCapability), { replace: true });
        }
      } catch {
        if (!cancelled) setFailed(true);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [id, navigate, hasCapability, markAsRead]);

  useEffect(() => {
    if (!failed) return;
    const timer = window.setTimeout(() => navigate(ROUTES.NOTIFICATIONS, { replace: true }), 1200);
    return () => window.clearTimeout(timer);
  }, [failed, navigate]);

  return (
    <div className="flex flex-col items-center justify-center gap-3 py-16">
      <Loader size="sm" />
      <p className="text-sm text-muted-foreground">
        {failed
          ? t("notificationRedirect.not_found")
          : t("notificationRedirect.opening")}
      </p>
    </div>
  );
};
