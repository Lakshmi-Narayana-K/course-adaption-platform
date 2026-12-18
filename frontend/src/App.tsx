import { MotionConfig } from "motion/react";
import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";

import { useAuth } from "./auth/AuthContext";
import { Layout } from "./components/Layout";
import { Spinner } from "./components/ui";
import { ApprovalsPage } from "./pages/ApprovalsPage";
import { BatchesPage } from "./pages/BatchesPage";
import { ContactsPage } from "./pages/ContactsPage";
import { ContentQueuePage } from "./pages/ContentQueuePage";
import { CourseDetailPage } from "./pages/CourseDetailPage";
import { CoursesPage } from "./pages/CoursesPage";
import { LoginPage } from "./pages/LoginPage";
import { DeliveryPage } from "./pages/DeliveryPage";
import { ProgramOpsQueuePage } from "./pages/ProgramOpsQueuePage";
import { RolloutDetailPage } from "./pages/RolloutDetailPage";
import { RolloutsPage } from "./pages/RolloutsPage";
import { PlatformAdminPage } from "./pages/PlatformAdminPage";
import { TermCalendarsPage } from "./pages/TermCalendarsPage";
import { TransactionsPage } from "./pages/TransactionsPage";

const DashboardPage = lazy(() => import("./pages/DashboardPage"));

export function App() {
  const { user, loading } = useAuth();

  if (loading) return <Spinner label="Loading session…" />;
  const canViewDashboard = Boolean(user?.permissions.includes("view_dashboard"));
  const canViewInternal = Boolean(user?.permissions.includes("view_internal"));
  const canApprove = Boolean(user?.permissions.includes("approve_outgoing"));
  const canPrepareContent = Boolean(user?.permissions.includes("prepare_content"));
  const canLoadTeachOs = Boolean(user?.permissions.includes("load_teachos"));
  const canViewDelivery = Boolean(user?.permissions.includes("view_delivery"));
  const canManagePlatform = Boolean(user?.permissions.includes("manage_platform"));
  const canManageBatches = Boolean(user?.permissions.includes("manage_batches"));
  const home = canViewDashboard
    ? "/dashboard"
    : canPrepareContent
      ? "/content"
      : canLoadTeachOs
        ? "/program-ops"
        : canViewDelivery
          ? "/delivery"
          : "/rollouts";

  return (
    <MotionConfig reducedMotion="user">
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        {user ? (
          <Route element={<Layout />}>
            <Route index element={<Navigate to={home} replace />} />
            {canViewDashboard && (
              <Route
                path="/dashboard"
                element={
                  <Suspense fallback={<Spinner />}>
                    <DashboardPage />
                  </Suspense>
                }
              />
            )}
            {canApprove && <Route path="/approvals" element={<ApprovalsPage />} />}
            {canPrepareContent && <Route path="/content" element={<ContentQueuePage />} />}
            {canLoadTeachOs && <Route path="/program-ops" element={<ProgramOpsQueuePage />} />}
            {canViewDelivery && <Route path="/delivery" element={<DeliveryPage />} />}
            <Route path="/rollouts" element={<RolloutsPage />} />
            <Route path="/rollouts/:rolloutId" element={<RolloutDetailPage />} />
            <Route path="/courses" element={<CoursesPage />} />
            <Route path="/courses/:courseId" element={<CourseDetailPage />} />
            {canViewDashboard && <Route path="/transactions" element={<TransactionsPage />} />}
            {canViewInternal && <Route path="/contacts" element={<ContactsPage />} />}
            {canViewInternal && <Route path="/calendars" element={<TermCalendarsPage />} />}
            {canManageBatches && <Route path="/batches" element={<BatchesPage />} />}
            {canManagePlatform && <Route path="/platform-admin" element={<PlatformAdminPage />} />}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        ) : (
          <Route path="*" element={<Navigate to="/login" replace />} />
        )}
      </Routes>
    </MotionConfig>
  );
}
