import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";

import { useAuth } from "./auth/AuthContext";
import { Layout } from "./components/Layout";
import { Spinner } from "./components/ui";
import { isInternal } from "./lib/format";
import { ChangeRequestDetailPage } from "./pages/ChangeRequestDetailPage";
import { ChangeRequestsPage } from "./pages/ChangeRequestsPage";
import { ContactsPage } from "./pages/ContactsPage";
import { CourseDetailPage } from "./pages/CourseDetailPage";
import { CoursesPage } from "./pages/CoursesPage";
import { LoginPage } from "./pages/LoginPage";
import { RolloutDetailPage } from "./pages/RolloutDetailPage";
import { RolloutsPage } from "./pages/RolloutsPage";
import { SlotTrackerPage } from "./pages/SlotTrackerPage";

const DashboardPage = lazy(() => import("./pages/DashboardPage"));

export function App() {
  const { user, loading } = useAuth();

  if (loading) return <Spinner label="Loading session…" />;
  const internal = user ? isInternal(user.role) : false;

  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      {user ? (
        <Route element={<Layout />}>
          <Route index element={<Navigate to={internal ? "/dashboard" : "/rollouts"} replace />} />
          {internal && (
            <Route
              path="/dashboard"
              element={
                <Suspense fallback={<Spinner />}>
                  <DashboardPage />
                </Suspense>
              }
            />
          )}
          {internal && <Route path="/slots" element={<SlotTrackerPage />} />}
          <Route path="/rollouts" element={<RolloutsPage />} />
          <Route path="/rollouts/:rolloutId" element={<RolloutDetailPage />} />
          <Route path="/requests" element={<ChangeRequestsPage />} />
          <Route path="/requests/:requestId" element={<ChangeRequestDetailPage />} />
          <Route path="/courses" element={<CoursesPage />} />
          <Route path="/courses/:courseId" element={<CourseDetailPage />} />
          <Route path="/contacts" element={<ContactsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      ) : (
        <Route path="*" element={<Navigate to="/login" replace />} />
      )}
    </Routes>
  );
}
