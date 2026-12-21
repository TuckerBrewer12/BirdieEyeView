import { Link, useLocation } from "react-router-dom";
import { AuthCard, Button, CardDescription, Field, FieldLabel, Input } from "@/brand";
import { useAuth } from "@/context/auth";
import { carryEmail } from "../authModel";
import { AuthLink } from "../components/AuthLink";
import { AuthNotice } from "../components/AuthNotice";
import { useForgotPasswordViewModel, type ForgotPasswordArrival } from "./useForgotPasswordViewModel";

export function ForgotPasswordPage() {
  const routeState: unknown = useLocation().state;
  const viewModel = useForgotPasswordViewModel(useAuth(), (routeState ?? {}) as ForgotPasswordArrival);
  const signInState = carryEmail(routeState, viewModel.sentTo ?? viewModel.email);

  if (viewModel.sentTo) {
    return (
      <AuthCard title="Check your email">
        <CardDescription className="text-sm">
          If <strong className="font-semibold text-foreground">{viewModel.sentTo}</strong> has an account,
          we’ve sent a link to reset the password. It can take a minute.
        </CardDescription>
        <AuthNotice tone="error">{viewModel.error}</AuthNotice>
        <Button size="lg" nativeButton={false} render={<Link to="/login" state={signInState} />}>
          Back to sign in
        </Button>
        <p className="text-center text-sm text-muted-foreground">
          {viewModel.sentAgain ? "Sent again. " : "Didn’t get it? "}
          <Button
            variant="link"
            size="inline"
            className="font-semibold"
            disabled={viewModel.sendingAgain}
            onClick={viewModel.sendAgain}
          >
            {viewModel.sendingAgain ? "Sending…" : "Send again"}
          </Button>
        </p>
      </AuthCard>
    );
  }

  return (
    <AuthCard
      title="Reset password"
      description="We’ll email you a reset link."
      footer={
        <p>
          Remembered it?{" "}
          <AuthLink to="/login" state={signInState}>
            Back to sign in
          </AuthLink>
        </p>
      }
    >
      <form
        className="flex flex-col gap-4"
        onSubmit={(event) => {
          event.preventDefault();
          viewModel.submit();
        }}
      >
        <AuthNotice tone="error">{viewModel.error}</AuthNotice>

        <Field>
          <FieldLabel htmlFor="forgot-email">Email</FieldLabel>
          <Input
            id="forgot-email"
            type="email"
            value={viewModel.email}
            onChange={(event) => viewModel.setEmail(event.target.value)}
            required
            autoComplete="email"
          />
        </Field>

        <Button type="submit" size="lg" className="mt-1" disabled={viewModel.submitting}>
          {viewModel.submitting ? "Sending link…" : "Send reset link"}
        </Button>
      </form>
    </AuthCard>
  );
}
