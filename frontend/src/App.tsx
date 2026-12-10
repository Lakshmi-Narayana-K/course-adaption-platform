import { MotionConfig } from "motion/react";
import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";

import { useAuth } from "./auth/AuthContext";
import { Layout } from "./components/Layout";
import { Spinner } from "./components/ui";
import { ApprovalsPage } from "./pages/ApprovalsPage";
import { ChangeRequestDetailPage } from "./pages/ChangeRequestDetailPage";
import { ChangeRequestsPage } from "./pages/ChangeRequestsPage";
import { ContactsPage } from "./pages/ContactsPage";
import { CourseDetailPage } from "./pages/CourseDetailPage";
import { CoursesPage } from "./pages/CoursesPage";
import { LoginPage } from "./pages/LoginPage";
import { RolloutDetailPage } from "./pages/RolloutDetailPage";
import { RolloutsPage } from "./pages/RolloutsPage";

const DashboardPage = lazy(() => import("./pages/DashboardPage"));

export function App() {
  const { user, loading } = useAuth();

  if (loading) return <Spinner label="Loading session…" />;
  const canViewDashboard = Boolean(user?.permissions.includes("view_dashboard"));
  const canViewInternal = Boolean(user?.permissions.includes("view_internal"));
  const canApprove = Boolean(user?.permissions.includes("approve_outgoing"));

  return (
    <MotionConfig reducedMotion="user">
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        {user ? (
          <Route element={<Layout />}>
            <Route index element={<Navigate to={canViewDashboard ? "/dashboard" : "/rollouts"} replace />} />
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
            <Route path="/rollouts" element={<RolloutsPage />} />
            <Route path="/rollouts/:rolloutId" element={<RolloutDetailPage />} />
            <Route path="/requests" element={<ChangeRequestsPage />} />
            <Route path="/requests/:requestId" element={<ChangeRequestDetailPage />} />
            <Route path="/courses" element={<CoursesPage />} />
            <Route path="/courses/:courseId" element={<CourseDetailPage />} />
            {canViewInternal && <Route path="/contacts" element={<ContactsPage />} />}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        ) : (
          <Route path="*" element={<Navigate to="/login" replace />} />
        )}
      </Routes>
    </MotionConfig>
  );
}
