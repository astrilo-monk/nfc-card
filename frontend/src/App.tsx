import { QueryClient } from "@tanstack/react-query";
import { lazy, Suspense } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Spinner } from "./components/ui";
import { ApiError } from "./lib/api";
import { useMe } from "./lib/hooks";
import { ForgotPassword, Login, ResetPassword } from "./pages/AuthPages";
import Landing from "./pages/Landing";
import ReviewPage from "./pages/ReviewPage";

// Dashboard code is split out so the customer QR page stays light on low-end phones.
const AppShell = lazy(() => import("./components/AppShell"));
const AppIndex = lazy(() => import("./pages/app/AppIndex"));
const Admin = lazy(() => import("./pages/app/Admin"));
const Overview = lazy(() => import("./pages/app/Overview"));
const Reviews = lazy(() => import("./pages/app/Reviews"));
import { PlanGate } from "./components/PlanGate";
const Insights = lazy(() => import("./pages/app/Insights"));
const Complaints = lazy(() => import("./pages/app/Complaints"));
const QrCodes = lazy(() => import("./pages/app/QrCodes"));
const Reports = lazy(() => import("./pages/app/Reports"));
const Settings = lazy(() => import("./pages/app/Settings"));

export const makeQueryClient = () => new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      retry: (count, err) => !(err instanceof ApiError && err.status > 0 && err.status < 500) && count < 2,
    },
  },
});

function RequireAuth({ children }: { children: React.ReactNode }) {
  const me = useMe();
  const loc = useLocation();
  if (me.isPending) return <Spinner />;
  if (!me.data) return <Navigate to={`/login?next=${encodeURIComponent(loc.pathname + loc.search)}`} replace />;
  return <>{children}</>;
}

export function AppRoutes() {
  return (
    <Suspense fallback={<Spinner />}>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/r/:slug" element={<ReviewPage />} />
        <Route path="/login" element={<Login />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />
        <Route path="/app" element={<RequireAuth><AppIndex /></RequireAuth>} />
        <Route path="/admin" element={<RequireAuth><Admin /></RequireAuth>} />
        <Route path="/app/b/:bid" element={<RequireAuth><AppShell /></RequireAuth>}>
          <Route index element={<Navigate to="overview" replace />} />
          <Route path="overview" element={<Overview />} />
          <Route path="reviews" element={<Reviews />} />
          <Route path="insights" element={<PlanGate feature="insights"><Insights /></PlanGate>} />
          <Route path="complaints" element={<Complaints />} />
          <Route path="qr" element={<QrCodes />} />
          <Route path="reports" element={<Reports />} />
          <Route path="settings" element={<Settings />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}
