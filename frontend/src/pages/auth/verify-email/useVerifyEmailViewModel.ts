import { messageFrom } from "@/lib/userFacingErrors";
import type { AuthActions, SessionCheck } from "../authActions";
import { isExpiredLink } from "../expiredLink";
import { useVerifyEmail } from "../useVerifyEmail";

export type VerifyEmailStatus = "verifying" | "verified" | "expired" | "failed";

export interface VerifyEmailViewModel {
  status: VerifyEmailStatus;
  error: string | null;
  continueTo: string;
}

export function useVerifyEmailViewModel(
  auth: Pick<AuthActions, "verifyEmail">,
  session: Pick<SessionCheck, "userId">,
  token: string,
): VerifyEmailViewModel {
  const trimmedToken = token.trim();
  const verification = useVerifyEmail(auth, trimmedToken);
  const continueTo = session.userId ? "/" : "/login";

  if (!trimmedToken) return { status: "expired", error: null, continueTo };
  if (verification.isSuccess) return { status: "verified", error: null, continueTo };
  if (verification.isError) {
    const error = messageFrom(verification.error, "Could not verify email.");
    return isExpiredLink(error)
      ? { status: "expired", error: null, continueTo }
      : { status: "failed", error, continueTo };
  }
  return { status: "verifying", error: null, continueTo };
}
