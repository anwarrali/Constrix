import { Suspense, useCallback, useEffect, useState } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { Sidebar } from "../components/shared/Sidebar/Sidebar";
import { Topbar } from "../components/shared/Topbar/Topbar";
import { ProjectWorkspaceProvider } from "../features/projects/context/ProjectWorkspaceContext";
import { RouteFallback } from "../components/shared/RouteFallback";
import { useDirection } from "../hooks/useDirection";
import { useLayoutStore } from "../app/store/layout.store";

export const DashboardLayout = () => {
  useDirection();
  const { t } = useTranslation();
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const railCollapsed = useLayoutStore((state) => state.railCollapsed);
  const closeMenu = useCallback(() => setMenuOpen(false), []);

  useEffect(closeMenu, [location.pathname, closeMenu]);

  useEffect(() => {
    if (!menuOpen) return;
    const onKey = (event: KeyboardEvent) => { if (event.key === "Escape") closeMenu(); };
    document.addEventListener("keydown", onKey);
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = previous;
    };
  }, [menuOpen, closeMenu]);

  return (
    <ProjectWorkspaceProvider>
      <div className="flex h-screen overflow-hidden">
        <a href="#main-content" className="sr-only z-[60] bg-primary px-3 py-2 text-sm text-primary-foreground focus:not-sr-only focus:fixed focus:start-2 focus:top-2">
          {t("nav.skipToContent")}
        </a>
        <Sidebar className="hidden lg:flex" collapsed={railCollapsed} />

        {menuOpen && (
          <div className="fixed inset-0 z-50 flex lg:hidden" role="dialog" aria-modal="true" aria-label={t("nav.menu")}>
            <button type="button" aria-label={t("nav.closeMenu")} onClick={closeMenu}
              className="absolute inset-0 h-full w-full cursor-default border-none bg-black/55" />
            <Sidebar className="relative z-10" onNavigate={closeMenu} />
          </div>
        )}

        <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
          <Topbar onOpenMenu={() => setMenuOpen(true)} />
          <main id="main-content" className="flex-1 overflow-y-auto bg-background">
            <div className="page-container">
              <Suspense fallback={<RouteFallback />}>
                <Outlet />
              </Suspense>
            </div>
          </main>
        </div>
      </div>
    </ProjectWorkspaceProvider>
  );
};
