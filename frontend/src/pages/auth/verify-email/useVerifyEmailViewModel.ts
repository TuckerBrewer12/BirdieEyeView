import { messageFrom } from "@/lib/userFacingErrors";
import type { AuthActions } from "../authActions";
import { isExpiredLink } from "../authModel";
import { useVerifyEmail } from "../useVerifyEmail";

export type VerifyEmailStatus = "verifying" | "verified" | "expired" | "failed";

export interface VerifyEmailViewModel {
  status: VerifyEmailStatus;
  serverMessage: string | null;
}

export function useVerifyEmailViewModel(
  auth: Pick<AuthActions, "verifyEmail">,
  token: string,
): VerifyEmailViewModel {
  const trimmedToken = token.trim();
  const verification = useVerifyEmail(auth, trimmedToken);

  if (!trimmedToken) return { status: "expired", serverMessage: null };
  if (verification.isSuccess) return { status: "verified", serverMessage: verification.data };
  if (verification.isError) {
    const message = messageFrom(verification.error, "Could not verify email.");
    return { status: isExpiredLink(message) ? "expired" : "failed", serverMessage: message };
  }
  return { status: "verifying", serverMessage: null };
}
