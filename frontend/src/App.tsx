import { BrowserRouter, Routes, Route, Navigate, useLocation, useNavigate, useNavigationType } from "react-router-dom";
import { Suspense, useCallback, useEffect, type ReactNode } from "react";
import { AuthProvider } from "./context/AuthContext";
import { useAuth } from "./context/auth";
import { ScanSessionProvider } from "./pages/scan/ScanSessionProvider";
import { needsSignIn, returnPathFrom, signInReturnFor } from "./pages/auth/signInReturnModel";
import { LandingPage } from "./pages/landing-page";
import {
  AnalyticsPage,
  AppLayout,
  CareerPage,
  CourseDetailPage,
  CoursesPage,
  DashboardPage,
  FriendsInboxPage,
  PrefetchSignedInPages,
  RoundDetailPage,
  RoundsPage,
  ScanPage,
  SettingsPage,
  SocialPage,
} from "./app/signedInPages";
import { BrandHarness } from "./brand/BrandHarness";
import { lazyWithPreload, usePreloadAfterPageLoad } from "./lib/lazyWithPreload";

const authPages = () => import("./pages/auth");
const LoginPage = lazyWithPreload(() => authPages().then((m) => m.LoginPage));
const RegisterPage = lazyWithPreload(() => authPages().then((m) => m.RegisterPage));
const ForgotPasswordPage = lazyWithPreload(() => authPages().then((m) => m.ForgotPasswordPage));
const ResetPasswordPage = lazyWithPreload(() => authPages().then((m) => m.ResetPasswordPage));
const VerifyEmailPage = lazyWithPreload(() => authPages().then((m) => m.VerifyEmailPage));
const VerifyPendingPage = lazyWithPreload(() => authPages().then((m) => m.VerifyPendingPage));
const SIGN_IN_PAGES = [LoginPage, RegisterPage];

function ScrollToTop() {
  const { pathname } = useLocation();
  const navType = useNavigationType();
  useEffect(() => {
    if (navType !== "POP") window.scrollTo(0, 0);
  }, [pathname, navType]);
  return null;
}

function BrandRoutes() {
  return (
    <Routes>
      <Route path="/__brand__/:story" element={<BrandHarness />} />
    </Routes>
  );
}

function RootRoutes() {
  const location = useLocation();

  if (import.meta.env.DEV && location.pathname.startsWith("/__brand__")) {
    return <BrandRoutes />;
  }

  return (
    <AuthProvider>
      <UserScanSession>
        <PrefetchSignedInPages />
        <Suspense fallback={null}>
          <AppRoutes />
        </Suspense>
      </UserScanSession>
    </AuthProvider>
  );
}

function UserScanSession({ children }: { children: ReactNode }) {
  const { userId } = useAuth();
  const navigate = useNavigate();
  const openScan = useCallback(() => void navigate("/scan", { replace: true }), [navigate]);
  return (
    <ScanSessionProvider signedIn={userId != null} openScan={openScan}>
      {children}
    </ScanSessionProvider>
  );
}

function SignedOutRedirect({ signedOutByUser }: { signedOutByUser: boolean }) {
  const location = useLocation();
  if (!signedOutByUser && needsSignIn(location.pathname)) {
    return <Navigate to="/login" replace state={signInReturnFor(location)} />;
  }
  return <Navigate to="/" replace />;
}

function AppRoutes() {
  const { userId, loading, signedOutByUser } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <div className="text-muted-foreground">Loading…</div>
      </div>
    );
  }

  if (!userId) {
    return <SignedOutRoutes signedOutByUser={signedOutByUser} />;
  }

  if (location.pathname === "/verify-email") {
    return (
      <Routes>
        <Route path="/verify-email" element={<VerifyEmailPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    );
  }

  return (
    <AppLayout>
      <Suspense fallback={null}>
        <Routes>
          <Route path="/" element={<DashboardPage userId={userId} />} />
          <Route path="/rounds" element={<RoundsPage userId={userId} />} />
          <Route path="/rounds/:roundId" element={<RoundDetailPage userId={userId} />} />
          <Route path="/courses" element={<CoursesPage userId={userId} />} />
          <Route path="/courses/:courseId" element={<CourseDetailPage userId={userId} />} />
          <Route path="/scan" element={<ScanPage userId={userId} />} />
          <Route path="/analytics" element={<AnalyticsPage userId={userId} />} />
          <Route path="/the-lab" element={<Navigate to="/analytics?tab=profile" replace />} />
          <Route path="/social" element={<SocialPage userId={userId} />} />
          <Route path="/career" element={<CareerPage userId={userId} />} />
          <Route path="/inbox" element={<FriendsInboxPage userId={userId} />} />
          <Route path="/settings" element={<SettingsPage userId={userId} />} />
          <Route path="*" element={<Navigate to={returnPathFrom(location.state) ?? "/"} replace />} />
        </Routes>
      </Suspense>
    </AppLayout>
  );
}

function SignedOutRoutes({ signedOutByUser }: { signedOutByUser: boolean }) {
  usePreloadAfterPageLoad(SIGN_IN_PAGES);
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route path="/verify-email" element={<VerifyEmailPage />} />
      <Route path="/verify-pending" element={<VerifyPendingPage />} />
      <Route path="*" element={<SignedOutRedirect signedOutByUser={signedOutByUser} />} />
    </Routes>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <ScrollToTop />
      <RootRoutes />
    </BrowserRouter>
  );
}
