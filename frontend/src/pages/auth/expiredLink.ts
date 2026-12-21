const EXPIRED_LINK = /invalid or expired (reset|verification) token/i;

export function isExpiredLink(message: string | null | undefined): boolean {
  return message != null && EXPIRED_LINK.test(message);
}
