import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { AppLayout } from "@/components/AppLayout";
import { RequireAuth } from "@/components/RequireAuth";
import { Loading } from "@/components/ui/misc";
import Landing from "@/pages/Landing";
import { ForgotPassword, Login, Register, ResetPassword } from "@/pages/Auth";

const Dashboard = lazy(() => import("@/pages/Dashboard"));
const Resumes = lazy(() => import("@/pages/Resumes"));
const InterviewSetup = lazy(() => import("@/pages/InterviewSetup"));
const LiveInterview = lazy(() => import("@/pages/LiveInterview"));
const History = lazy(() => import("@/pages/History"));
const Report = lazy(() => import("@/pages/Report"));
const Analytics = lazy(() => import("@/pages/Analytics"));
const Learning = lazy(() => import("@/pages/Learning"));
const Settings = lazy(() => import("@/pages/Settings"));
const Admin = lazy(() => import("@/pages/Admin"));
const NotFound = lazy(() => import("@/pages/NotFound"));

export default function App() {
  return (
    <Suspense fallback={<Loading />}>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />
        <Route element={<RequireAuth><AppLayout /></RequireAuth>}>
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/resumes" element={<Resumes />} />
          <Route path="/interviews" element={<History />} />
          <Route path="/interviews/new" element={<InterviewSetup />} />
          <Route path="/interviews/:id/live" element={<LiveInterview />} />
          <Route path="/interviews/:id/report" element={<Report />} />
          <Route path="/analytics" element={<Analytics />} />
          <Route path="/learning" element={<Learning />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="/admin" element={<RequireAuth admin><Admin /></RequireAuth>} />
          <Route path="/home" element={<Navigate to="/dashboard" replace />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
