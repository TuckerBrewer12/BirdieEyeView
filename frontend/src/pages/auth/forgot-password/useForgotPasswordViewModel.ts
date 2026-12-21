import { useCallback, useState } from "react";
import { messageFrom } from "@/lib/userFacingErrors";
import type { AuthActions } from "../authActions";
import { useRequestReset } from "../useRequestReset";

export interface ForgotPasswordArrival {
  email?: string | null;
}

export interface ForgotPasswordViewModel {
  email: string;
  setEmail: (email: string) => void;
  error: string | null;
  submitting: boolean;
  submit: () => void;
  sentTo: string | null;
  sendAgain: () => void;
  sendingAgain: boolean;
  sentAgain: boolean;
}

export function useForgotPasswordViewModel(
  auth: Pick<AuthActions, "forgotPassword">,
  arrival: ForgotPasswordArrival = {},
): ForgotPasswordViewModel {
  const [email, setEmail] = useState(() => (arrival.email ?? "").trim());
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [sentAgain, setSentAgain] = useState(false);
  const request = useRequestReset(auth);
  const { mutate: requestReset } = request;

  const submit = useCallback(() => {
    const address = email.trim();
    requestReset(address, { onSuccess: () => setSentTo(address) });
  }, [email, requestReset]);

  const sendAgain = useCallback(() => {
    if (!sentTo) return;
    setSentAgain(false);
    requestReset(sentTo, { onSuccess: () => setSentAgain(true) });
  }, [sentTo, requestReset]);

  return {
    email,
    setEmail,
    error: request.error ? messageFrom(request.error, "Could not send reset email.") : null,
    submitting: !sentTo && request.isPending,
    submit,
    sentTo,
    sendAgain,
    sendingAgain: !!sentTo && request.isPending,
    sentAgain,
  };
}
