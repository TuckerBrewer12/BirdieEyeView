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
}

export function useForgotPasswordViewModel(
  auth: Pick<AuthActions, "forgotPassword">,
  arrival: ForgotPasswordArrival = {},
): ForgotPasswordViewModel {
  const [email, setEmail] = useState(() => (arrival.email ?? "").trim());
  const [sentTo, setSentTo] = useState<string | null>(null);
  const request = useRequestReset(auth);
  const { mutate: requestReset } = request;

  const send = useCallback(
    (address: string) => requestReset(address, { onSuccess: () => setSentTo(address) }),
    [requestReset],
  );
  const submit = useCallback(() => send(email.trim()), [email, send]);
  const sendAgain = useCallback(() => {
    if (sentTo != null) send(sentTo);
  }, [sentTo, send]);

  return {
    email,
    setEmail,
    error: request.error ? messageFrom(request.error, "Could not send reset email.") : null,
    submitting: request.isPending,
    submit,
    sentTo,
    sendAgain,
  };
}
