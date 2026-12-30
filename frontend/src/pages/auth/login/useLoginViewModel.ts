import { useCallback, useEffect, useState } from "react";
import { messageFrom } from "@/lib/userFacingErrors";
import type { AuthActions } from "../authActions";
import { isUnverifiedSignIn, signInWaitFor, tooManySignInsMessage } from "../authModel";
import { useLogin } from "../useLogin";
import { useResendVerification } from "../useResendVerification";

export interface LoginArrival {
  email?: string | null;
  flash?: string | null;
}

export interface LoginViewModel {
  email: string;
  setEmail: (email: string) => void;
  password: string;
  setPassword: (password: string) => void;

  notice: string | null;
  error: string | null;
  credentialsRefused: boolean;

  submitting: boolean;
  locked: boolean;
  submit: (onSignedIn: () => void) => void;

  canResendVerification: boolean;
  resending: boolean;
  resendVerification: () => void;
}

export function useLoginViewModel(
  auth: Pick<AuthActions, "login" | "resendVerification">,
  arrival: LoginArrival = {},
): LoginViewModel {
  const [email, setEmail] = useState(() => (arrival.email ?? "").trim());
  const [password, setPassword] = useState("");
  const [missingEmail, setMissingEmail] = useState(false);
  const [editedSinceSubmit, setEditedSinceSubmit] = useState(false);
  const [resentSinceSignIn, setResentSinceSignIn] = useState(false);
  const login = useLogin(auth);
  const resend = useResendVerification(auth);

  const { mutate: signIn, reset: resetLogin } = login;
  const { mutate: sendLink, reset: resetResend } = resend;
  const waitSeconds = signInWaitFor(login.error);

  useEffect(() => {
    if (waitSeconds == null) return;
    const unlock = setTimeout(resetLogin, waitSeconds * 1000);
    return () => clearTimeout(unlock);
  }, [waitSeconds, resetLogin]);

  const submit = useCallback(
    (onSignedIn: () => void) => {
      if (waitSeconds != null) return;
      setMissingEmail(false);
      setEditedSinceSubmit(false);
      setResentSinceSignIn(false);
      resetResend();
      signIn({ email: email.trim(), password }, { onSuccess: onSignedIn });
    },
    [waitSeconds, email, password, signIn, resetResend],
  );

  const resendVerification = useCallback(() => {
    const address = email.trim();
    if (!address) {
      setMissingEmail(true);
      return;
    }
    setMissingEmail(false);
    sendLink(address, { onSuccess: () => setResentSinceSignIn(true) });
  }, [email, sendLink]);

  const loginError =
    waitSeconds != null
      ? tooManySignInsMessage(waitSeconds)
      : login.error
        ? messageFrom(login.error, "Login failed")
        : null;
  const resendError = resend.error
    ? messageFrom(resend.error, "Could not resend verification email.")
    : null;

  return {
    email,
    setEmail: (next) => {
      setEmail(next);
      setMissingEmail(false);
      setEditedSinceSubmit(true);
    },
    password,
    setPassword: (next) => {
      setPassword(next);
      setEditedSinceSubmit(true);
    },
    notice: resend.data ?? (login.isIdle ? (arrival.flash ?? null) : null),
    error: missingEmail
      ? "Enter your email first to resend verification."
      : (resendError ?? (resentSinceSignIn ? null : loginError)),
    credentialsRefused:
      loginError != null && waitSeconds == null && !isUnverifiedSignIn(loginError) && !editedSinceSubmit,
    submitting: login.isPending,
    locked: waitSeconds != null,
    submit,
    canResendVerification: isUnverifiedSignIn(loginError),
    resending: resend.isPending,
    resendVerification,
  };
}
