import { useCallback, useEffect, useState } from "react";
import { messageFrom } from "@/lib/userFacingErrors";
import type { AuthActions } from "../authActions";
import {
  isRateLimited,
  isUnverifiedSignIn,
  lockoutMessage,
  lockoutSeconds,
  msUntilLockoutMessageChanges,
} from "../authModel";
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
  lockedOut: boolean;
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
  const [lockout, setLockout] = useState<{ until: number; now: number } | null>(null);
  const login = useLogin(auth);
  const resend = useResendVerification(auth);

  const { mutate: signIn, reset: resetLogin } = login;
  const { mutate: sendLink, reset: resetResend } = resend;

  useEffect(() => {
    if (!lockout) return;
    const msLeft = lockout.until - lockout.now;
    const timer = setTimeout(() => {
      const now = Date.now();
      if (now < lockout.until) {
        setLockout({ ...lockout, now });
        return;
      }
      setLockout(null);
      resetLogin();
    }, msUntilLockoutMessageChanges(msLeft));
    return () => clearTimeout(timer);
  }, [lockout, resetLogin]);

  const submit = useCallback(
    (onSignedIn: () => void) => {
      if (lockout) return;
      setMissingEmail(false);
      setEditedSinceSubmit(false);
      resetResend();
      signIn(
        { email: email.trim(), password },
        {
          onSuccess: onSignedIn,
          onError: (failure) => {
            const wait = lockoutSeconds(failure);
            if (wait == null) return;
            const now = Date.now();
            setLockout({ until: now + wait * 1000, now });
          },
        },
      );
    },
    [lockout, email, password, signIn, resetResend],
  );

  const resendVerification = useCallback(() => {
    const address = email.trim();
    if (!address) {
      setMissingEmail(true);
      return;
    }
    setMissingEmail(false);
    sendLink(address);
  }, [email, sendLink]);

  const loginError = lockout
    ? lockoutMessage(lockout.until - lockout.now)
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
      : (resendError ?? (resend.data ? null : loginError)),
    credentialsRefused:
      loginError != null && !isUnverifiedSignIn(loginError) && !isRateLimited(login.error) && !editedSinceSubmit,
    submitting: login.isPending,
    lockedOut: lockout != null,
    submit,
    canResendVerification: isUnverifiedSignIn(loginError),
    resending: resend.isPending,
    resendVerification,
  };
}
