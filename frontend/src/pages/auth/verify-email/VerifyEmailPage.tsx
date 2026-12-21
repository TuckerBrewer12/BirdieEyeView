import { Link, useSearchParams } from "react-router-dom";
import { AuthCard, Button, LoadingState } from "@/brand";
import { useAuth } from "@/context/auth";
import { AuthLink } from "../components/AuthLink";
import { AuthNotice } from "../components/AuthNotice";
import { LinkExpired } from "../components/LinkExpired";
import { useVerifyEmailViewModel } from "./useVerifyEmailViewModel";

export function VerifyEmailPage() {
  const [searchParams] = useSearchParams();
  const auth = useAuth();
  const viewModel = useVerifyEmailViewModel(auth, auth, searchParams.get("token") ?? "");

  if (viewModel.status === "verified") {
    return (
      <AuthCard title="You’re all set" description="Email verified. Your account is ready.">
        <Button size="lg" nativeButton={false} render={<Link to={viewModel.continueTo} replace />}>
          Continue
        </Button>
      </AuthCard>
    );
  }

  if (viewModel.status === "expired") {
    return (
      <LinkExpired
        description="This verification link has expired or was already used. We can send you a new one."
        newLinkTo="/verify-pending"
        footer={
          <p>
            Already verified? <AuthLink to="/login">Go to sign in</AuthLink>
          </p>
        }
      />
    );
  }

  return (
    <AuthCard
      title="Email verification"
      description="Once your email is verified you can sign in and start tracking rounds."
      footer={
        <>
          <p>
            <AuthLink to="/login">Go to sign in</AuthLink>
          </p>
          <p>
            <AuthLink to="/verify-pending">Need another confirmation email?</AuthLink>
          </p>
        </>
      }
    >
      {viewModel.status === "verifying" ? (
        <LoadingState className="h-auto py-3">Verifying your email…</LoadingState>
      ) : (
        <AuthNotice tone="error">{viewModel.error}</AuthNotice>
      )}
    </AuthCard>
  );
}
