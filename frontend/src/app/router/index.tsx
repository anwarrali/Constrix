import { lazy } from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { ROUTES } from "../../utils/constants";
import { ProtectedRoute } from "./ProtectedRoute";
import { WorkScopeGuard } from "./WorkScopeGuard";
import { PermissionGuard } from "./PermissionGuard";
import { OfficeRolesPage } from "../../features/admin/pages/OfficeRolesPage";
import {
  LEGACY_PROJECT_PREFIXES,
  LegacyProjectPrefixRedirect,
} from "./LegacyProjectPrefixRedirect";
import { PublicLayout } from "../../layouts/PublicLayout";
import { DashboardLayout } from "../../layouts/DashboardLayout";
import { AuthLayout } from "../../layouts/AuthLayout";
import { NotFoundPage } from "../../pages/NotFound/NotFoundPage";
import { WebPushBridge } from "./WebPushBridge";

const LandingPage = lazy(() => import("../../pages/landing/LandingPage").then((m) => ({ default: m.LandingPage })));
const LoginPage = lazy(() => import("../../pages/auth/LoginPage").then((m) => ({ default: m.LoginPage })));
const ForgotPasswordPage = lazy(() => import("../../pages/auth/ForgotPasswordPage").then((m) => ({ default: m.ForgotPasswordPage })));
const ResetPasswordPage = lazy(() => import("../../pages/auth/ResetPasswordPage").then((m) => ({ default: m.ResetPasswordPage })));

const DashboardSelectorPage = lazy(() => import("../../features/dashboard/DashboardSelectorPage").then((m) => ({ default: m.DashboardSelectorPage })));

const OwnerDashboard = lazy(() => import("../../features/dashboard/owner/pages/OwnerDashboard").then((m) => ({ default: m.OwnerDashboard })));
const ExecutiveOverviewPage = lazy(() => import("../../features/dashboard/owner/pages/ExecutiveOverviewPage").then((m) => ({ default: m.ExecutiveOverviewPage })));
const AdminDashboard = lazy(() => import("../../features/dashboard/admin/pages/AdminDashboard").then((m) => ({ default: m.AdminDashboard })));
const AccessControlPage = lazy(() => import("../../features/admin/pages/AccessControlPage").then((m) => ({ default: m.AccessControlPage })));
const EngineerDashboard = lazy(() => import("../../features/dashboard/engineer/pages/EngineerDashboard").then((m) => ({ default: m.EngineerDashboard })));
const ConsultantDashboard = lazy(() => import("../../features/dashboard/consultant/pages/ConsultantDashboard").then((m) => ({ default: m.ConsultantDashboard })));
const ConsultantReviewsPage = lazy(() => import("../../features/dashboard/consultant/pages/ConsultantReviewsPage").then((m) => ({ default: m.ConsultantReviewsPage })));
const ConsultantReviewDetailPage = lazy(() => import("../../features/dashboard/consultant/pages/ConsultantReviewDetailPage").then((m) => ({ default: m.ConsultantReviewDetailPage })));

const ProjectsPage = lazy(() => import("../../features/projects/pages/ProjectsPage").then((m) => ({ default: m.ProjectsPage })));
const ProjectDetailPage = lazy(() => import("../../features/projects/pages/ProjectDetailPage").then((m) => ({ default: m.ProjectDetailPage })));
const ProjectSchedulePage = lazy(() => import("../../features/projects/pages/ProjectSchedulePage").then((m) => ({ default: m.ProjectSchedulePage })));
const TasksPage = lazy(() => import("../../features/tasks/pages/TasksPage").then((m) => ({ default: m.TasksPage })));
const TaskDetailPage = lazy(() => import("../../features/tasks/pages/TaskDetailPage").then((m) => ({ default: m.TaskDetailPage })));
const DocumentsPage = lazy(() => import("../../features/documents/pages/DocumentsPage").then((m) => ({ default: m.DocumentsPage })));
const NotificationsPage = lazy(() => import("../../features/notifications/pages/NotificationsPage").then((m) => ({ default: m.NotificationsPage })));
const NotificationRedirectPage = lazy(() => import("../../features/notifications/pages/NotificationRedirectPage").then((m) => ({ default: m.NotificationRedirectPage })));
const UsersPage = lazy(() => import("../../features/users/pages/UserPage").then((m) => ({ default: m.UsersPage })));
const ProfilePage = lazy(() => import("../../features/users/pages/ProfilePage").then((m) => ({ default: m.ProfilePage })));
const CostClaimsPage = lazy(() => import("../../features/costs/pages/CostClaimsPage").then((m) => ({ default: m.CostClaimsPage })));
const IssuesPage = lazy(() => import("../../features/issues/pages/IssuesPage").then((m) => ({ default: m.IssuesPage })));
const DesignChangesPage = lazy(() => import("../../features/design-changes/pages/DesignChangesPage").then((m) => ({ default: m.DesignChangesPage })));
const SiteReportsPage = lazy(() => import("../../features/site-reports/pages/SiteReportsPage").then((m) => ({ default: m.SiteReportsPage })));
const ProjectTeamPage = lazy(() => import("../../features/projects/pages/ProjectTeamPage").then((m) => ({ default: m.ProjectTeamPage })));
const ProjectPartiesPage = lazy(() => import("../../features/projects/pages/ProjectPartiesPage").then((m) => ({ default: m.ProjectPartiesPage })));
const MilestonesPage = lazy(() => import("../../features/milestones/pages/MilestonesPage").then((m) => ({ default: m.MilestonesPage })));
const MessagesPage = lazy(() => import("../../features/messages/pages/MessagesPage").then((m) => ({ default: m.MessagesPage })));
const EvidencePhotoArchivePage = lazy(() => import("../../features/photo-archive/pages/EvidencePhotoArchivePage").then((m) => ({ default: m.EvidencePhotoArchivePage })));
const VoiceReportsPage = lazy(() => import("../../features/voice/pages/VoiceReportsPage").then((m) => ({ default: m.VoiceReportsPage })));
const VoiceAssistantPage = lazy(() => import("../../features/voice/pages/VoiceAssistantPage").then((m) => ({ default: m.VoiceAssistantPage })));
const IFCWorkspacePage = lazy(() => import("../../features/ifc/pages/IFCWorkspacePage").then((m) => ({ default: m.IFCWorkspacePage })));
const AIIntelligencePage = lazy(() => import("../../features/ai-intelligence/pages/AIIntelligencePage").then((m) => ({ default: m.AIIntelligencePage })));
const AgentsPage = lazy(() => import("../../features/agents/pages/AgentsPage").then((m) => ({ default: m.AgentsPage })));
const CollaborationPage = lazy(() => import("../../features/collaboration/pages/CollaborationPage").then((m) => ({ default: m.CollaborationPage })));

export const Router = () => {
  return (
    <BrowserRouter>
      <WebPushBridge />
      <Routes>
        <Route element={<PublicLayout />}>
          <Route path={ROUTES.HOME} element={<LandingPage />} />
        </Route>

        <Route element={<AuthLayout />}>
          <Route path={ROUTES.LOGIN} element={<LoginPage />} />
          <Route path={ROUTES.FORGOT_PASSWORD} element={<ForgotPasswordPage />} />
          <Route path={ROUTES.RESET_PASSWORD} element={<ResetPasswordPage />} />
        </Route>

        <Route element={<ProtectedRoute />}>
          <Route element={<DashboardLayout />}>
            <Route path={ROUTES.DASHBOARD} element={<DashboardSelectorPage />} />

            <Route element={<WorkScopeGuard />}>
              <Route element={<PermissionGuard permissions={["client_portal.view"]} />}>
                <Route path={ROUTES.OWNER_DASHBOARD} element={<OwnerDashboard />} />
                <Route path={ROUTES.EXECUTIVE_OVERVIEW} element={<ExecutiveOverviewPage />} />
              </Route>
            </Route>

            <Route element={<PermissionGuard permissions={["platform.manage_users"]} />}>
              <Route path={ROUTES.ADMIN_DASHBOARD} element={<AdminDashboard />} />
              <Route path={ROUTES.USERS}           element={<UsersPage />} />
            </Route>
            <Route element={<PermissionGuard permissions={["platform.manage_users", "project.manage_members"]} requireAll />}>
              <Route path={ROUTES.ADMIN_TEAMS} element={<ProjectTeamPage />} />
            </Route>
            <Route element={<PermissionGuard permissions={["platform.manage_permissions"]} />}>
              <Route path={ROUTES.ADMIN_ACCESS_CONTROL} element={<AccessControlPage />} />
            </Route>
            <Route element={<PermissionGuard permissions={["org.manage_roles", "org.manage_disciplines"]} />}>
              <Route path={ROUTES.ADMIN_OFFICE_ROLES} element={<OfficeRolesPage />} />
            </Route>
            <Route element={<PermissionGuard permissions={["project.manage_members"]} />}>
              <Route path={ROUTES.ADMIN_PROJECT_TEAM} element={<ProjectTeamPage />} />
            </Route>
            <Route element={<PermissionGuard permissions={["project.manage_parties"]} />}>
              <Route path={ROUTES.ADMIN_PROJECT_TEAM.replace("/team", "/parties")} element={<ProjectPartiesPage />} />
            </Route>

            <Route path={ROUTES.NOTIFICATION_DETAIL} element={<NotificationRedirectPage />} />

            <Route path={ROUTES.PROJECTS} element={<ProjectsPage />} />
            <Route element={<PermissionGuard permissions={["task.view_all"]} />}>
              <Route path={ROUTES.PROJECT_DETAIL}    element={<ProjectDetailPage />} />
              <Route path={ROUTES.PROJECT_DASHBOARD} element={<ProjectDetailPage />} />
            </Route>
            <Route element={<PermissionGuard permissions={["task.view"]} hideFromClients />}>
              <Route path={ROUTES.PROJECT_MY_WORK}   element={<EngineerDashboard />} />
              <Route path={ROUTES.PROJECT_TASKS}     element={<TasksPage />} />
              <Route path={ROUTES.PROJECT_TASK_DETAIL} element={<TaskDetailPage />} />
            </Route>
            <Route element={<PermissionGuard permissions={["task.view"]} />}>
              <Route path={ROUTES.PROJECT_MESSAGES}  element={<MessagesPage />} />
              <Route path={ROUTES.PROJECT_NOTIFICATIONS} element={<NotificationsPage />} />
              <Route path={ROUTES.PROJECT_EVIDENCE}  element={<EvidencePhotoArchivePage />} />
              <Route path={ROUTES.PROJECT_COLLABORATION} element={<CollaborationPage />} />
              <Route path={ROUTES.PROJECT_REQUESTS}  element={<CollaborationPage initialTab="requests" />} />
              <Route path={ROUTES.PROJECT_SITE_VISITS} element={<CollaborationPage initialTab="schedule" />} />
              <Route path={ROUTES.PROJECT_ACTIVITY}  element={<CollaborationPage initialTab="activity" />} />
              <Route path={ROUTES.PROJECT_VOICE_ASSISTANT} element={<VoiceAssistantPage />} />
            </Route>

            <Route element={<PermissionGuard permissions={["document.view"]} />}>
              <Route path={ROUTES.PROJECT_DOCUMENTS} element={<DocumentsPage />} />
            </Route>
            <Route element={<PermissionGuard permissions={["site_report.view"]} />}>
              <Route path={ROUTES.PROJECT_SITE_REPORTS} element={<SiteReportsPage />} />
            </Route>
            <Route element={<PermissionGuard permissions={["issue.view"]} />}>
              <Route path={ROUTES.PROJECT_ISSUES} element={<IssuesPage />} />
            </Route>
            <Route element={<PermissionGuard permissions={["design_change.view"]} />}>
              <Route path={ROUTES.PROJECT_DESIGN_CHANGES} element={<DesignChangesPage />} />
            </Route>
            <Route element={<PermissionGuard permissions={["cost_validation.review", "client_portal.view"]} />}>
              <Route path={ROUTES.PROJECT_COSTS} element={<CostClaimsPage />} />
            </Route>

            <Route element={<PermissionGuard permissions={["schedule.view"]} hideFromClients />}>
              <Route path={ROUTES.PROJECT_SCHEDULE}   element={<ProjectSchedulePage />} />
            </Route>
            <Route element={<PermissionGuard permissions={["schedule.view"]} />}>
              <Route path={ROUTES.PROJECT_MILESTONES} element={<MilestonesPage />} />
            </Route>
            <Route element={<PermissionGuard permissions={["ifc.view"]} />}>
              <Route path={ROUTES.PROJECT_IFC} element={<IFCWorkspacePage />} />
            </Route>
            <Route element={<PermissionGuard permissions={["ai.view_insights"]} />}>
              <Route path={ROUTES.PROJECT_AI_INTELLIGENCE} element={<AIIntelligencePage />} />
            </Route>
            <Route element={<PermissionGuard permissions={["agents.view"]} />}>
              <Route path={ROUTES.PROJECT_AGENTS} element={<AgentsPage />} />
            </Route>

            <Route element={<PermissionGuard permissions={["task.review"]} />}>
              <Route path={ROUTES.PROJECT_REVIEW_QUEUE}   element={<ConsultantDashboard />} />
              <Route path={ROUTES.PROJECT_REVIEWS}        element={<ConsultantReviewsPage />} />
              <Route path={ROUTES.PROJECT_REVIEW_DETAIL}  element={<ConsultantReviewDetailPage />} />
              <Route path={ROUTES.PROJECT_REVIEW_HISTORY} element={<ConsultantReviewsPage history />} />
            </Route>
            <Route element={<PermissionGuard permissions={["field_evidence.verify"]} />}>
              <Route path={ROUTES.PROJECT_VOICE_REPORTS} element={<VoiceReportsPage />} />
            </Route>
            <Route element={<PermissionGuard permissions={["project.manage_members"]} />}>
              <Route path={ROUTES.PROJECT_TEAM} element={<ProjectTeamPage />} />
            </Route>
            <Route element={<PermissionGuard permissions={["project.manage_parties"]} />}>
              <Route path={ROUTES.PROJECT_PARTIES} element={<ProjectPartiesPage />} />
            </Route>

            {LEGACY_PROJECT_PREFIXES.map((prefix) => (
              <Route key={prefix} path={`${prefix}/*`} element={<LegacyProjectPrefixRedirect />} />
            ))}
            {LEGACY_PROJECT_PREFIXES.map((prefix) => (
              <Route key={`${prefix}-root`} path={prefix} element={<LegacyProjectPrefixRedirect />} />
            ))}

            <Route element={<WorkScopeGuard />}>
            <Route element={<PermissionGuard permissions={["task.view"]} hideFromClients />}>
              <Route path={ROUTES.TASKS}       element={<TasksPage />} />
              <Route path={ROUTES.TASK_DETAIL} element={<TaskDetailPage />} />
            </Route>
            <Route element={<PermissionGuard permissions={["document.view"]} />}>
              <Route path={ROUTES.DOCUMENTS} element={<DocumentsPage />} />
            </Route>
            <Route element={<PermissionGuard permissions={["site_report.view"]} />}>
              <Route path={ROUTES.SITE_REPORTS} element={<SiteReportsPage />} />
              <Route path={ROUTES.REPORTS}      element={<Navigate to={ROUTES.SITE_REPORTS} replace />} />
            </Route>
            <Route element={<PermissionGuard permissions={["issue.view"]} />}>
              <Route path={ROUTES.ISSUES} element={<IssuesPage />} />
            </Route>
            <Route element={<PermissionGuard permissions={["design_change.view"]} />}>
              <Route path={ROUTES.DESIGN_CHANGES} element={<DesignChangesPage />} />
            </Route>
            <Route element={<PermissionGuard permissions={["schedule.view"]} />}>
              <Route path={ROUTES.PROJECT_MILESTONES_PORTFOLIO} element={<MilestonesPage />} />
            </Route>
            <Route path={ROUTES.MESSAGES}        element={<MessagesPage />} />
            <Route path={ROUTES.MY_ACTIONS}      element={<CollaborationPage initialTab="actions" />} />
            <Route path={ROUTES.REQUESTS}        element={<CollaborationPage initialTab="requests" />} />
            <Route path={ROUTES.SCHEDULE}        element={<CollaborationPage initialTab="schedule" />} />
            </Route>
            <Route element={<PermissionGuard permissions={["project.manage_members"]} />}>
              <Route path={ROUTES.TEAM} element={<ProjectTeamPage />} />
            </Route>
            <Route element={<PermissionGuard permissions={["project.manage_parties"]} />}>
              <Route path={ROUTES.TEAM.replace("/team", "/parties")} element={<ProjectPartiesPage />} />
            </Route>

            <Route path={ROUTES.NOTIFICATIONS}   element={<NotificationsPage />} />
            <Route path={ROUTES.SETTINGS}        element={<ProfilePage />} />
            <Route path={ROUTES.CHANGE_PASSWORD} element={<ProfilePage />} />
          </Route>
        </Route>

        <Route path={ROUTES.NOT_FOUND} element={<NotFoundPage />} />
        <Route path="*" element={<Navigate to={ROUTES.NOT_FOUND} replace />} />
      </Routes>
    </BrowserRouter>
  );
};
