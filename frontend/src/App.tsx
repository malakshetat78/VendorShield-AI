import { lazy, Suspense, type ReactNode } from "react";
import { Link, Navigate, Route, Routes, useLocation } from "react-router-dom";
import Layout from "./components/Layout";
import { buttonClass, Empty, Loading } from "./components/ui";
import { useAuth, useUser } from "./lib/auth";
import type { Role } from "./lib/types";
import { ForcePassword, Login, Register } from "./pages/Access";

const Dashboard = lazy(() => import("./pages/Dashboard"));
const VendorDashboard = lazy(() => import("./pages/VendorDashboard"));
const Vendors = lazy(() => import("./pages/Vendors"));
const VendorDetails = lazy(() => import("./pages/VendorDetails"));
const Assessments = lazy(() => import("./pages/Assessments"));
const AssessmentPage = lazy(() => import("./pages/AssessmentPage"));
const QuestionnairePage = lazy(() => import("./pages/Questionnaire"));
const Documents = lazy(() => import("./pages/Documents"));
const Reports = lazy(() => import("./pages/Reports"));
const ReportView = lazy(() => import("./pages/ReportView"));
const Comparison = lazy(() => import("./pages/Comparison"));
const Users = lazy(() => import("./pages/Users"));
const AuditLogs = lazy(() => import("./pages/AuditLogs"));
const SettingsPage = lazy(() => import("./pages/Settings"));

/** Hides pages a role cannot use. The backend makes the real decision on every request. */
function Guard({ roles, children }: { roles: Role[]; children: ReactNode }) {
  return useUser().is(...roles) ? children : <Empty title="You do not have access to this page" action={<Link className={buttonClass()} to="/">Go to dashboard</Link>} />;
}
function Home() {
  return useUser().role === "vendor" ? <VendorDashboard /> : <Dashboard />;
}

export default function App() {
  const { user, ready } = useAuth();
  const loc = useLocation();
  if (!ready) return <Loading text="Starting VendorShield AI" />;
  if (!user) {
    return (
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="*" element={<Navigate to="/login" replace state={{ from: loc.pathname + loc.search }} />} />
      </Routes>
    );
  }
  if (user.must_change_password) return <ForcePassword />;
  const staff: Role[] = ["admin", "analyst"];
  return (
    <Suspense fallback={<Loading />}>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Home />} />
          <Route path="vendors" element={<Guard roles={staff}><Vendors /></Guard>} />
          <Route path="vendors/:id" element={<Guard roles={staff}><VendorDetails /></Guard>} />
          <Route path="assessments" element={<Guard roles={staff}><Assessments /></Guard>} />
          <Route path="assessments/:id" element={<AssessmentPage />} />
          <Route path="questionnaires" element={<Guard roles={["vendor"]}><Assessments /></Guard>} />
          <Route path="questionnaires/:id" element={<Guard roles={["vendor"]}><QuestionnairePage /></Guard>} />
          <Route path="documents" element={<Documents />} />
          <Route path="reports" element={<Reports />} />
          <Route path="reports/:id" element={<ReportView />} />
          <Route path="comparison" element={<Guard roles={staff}><Comparison /></Guard>} />
          <Route path="users" element={<Guard roles={["admin"]}><Users /></Guard>} />
          <Route path="audit-logs" element={<Guard roles={["admin"]}><AuditLogs /></Guard>} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="login" element={<AfterLogin />} />
          <Route path="register" element={<Navigate to="/" replace />} />
          <Route path="*" element={<Empty title="This page does not exist" action={<Link className={buttonClass()} to="/">Go to dashboard</Link>} />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
function AfterLogin() {
  const from = (useLocation().state as { from?: string } | null)?.from;
  return <Navigate to={from ?? "/"} replace />;
}
