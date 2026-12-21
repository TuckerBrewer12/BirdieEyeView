const MIN_PASSWORD_LENGTH = 8;

export interface NewPasswordErrors {
  password: string | null;
  confirm: string | null;
}

function newPasswordError(password: string): string | null {
  return password.length < MIN_PASSWORD_LENGTH ? `Password must be at least ${MIN_PASSWORD_LENGTH} characters.` : null;
}

export function newPasswordErrors(password: string, confirm: string): NewPasswordErrors {
  return {
    password: newPasswordError(password),
    confirm: confirm !== password ? "Passwords do not match." : null,
  };
}

export function hasErrors(errors: object): boolean {
  return Object.values(errors).some((message) => message != null);
}

export function isUnverifiedSignIn(message: string | null | undefined): boolean {
  return message?.toLowerCase().includes("email not verified") ?? false;
}

export function carryEmail(state: unknown, email: string): Record<string, unknown> {
  const carried: Record<string, unknown> = typeof state === "object" && state !== null ? { ...state } : {};
  delete carried.flash;
  delete carried.email;
  const address = email.trim();
  return address ? { ...carried, email: address } : carried;
}

export class AuthRequestError extends Error {
  readonly status: number;
  readonly retryAfterSeconds: number | null;

  constructor(message: string, status: number, retryAfterSeconds: number | null = null) {
    super(message);
    this.name = "AuthRequestError";
    this.status = status;
    this.retryAfterSeconds = retryAfterSeconds;
  }
}

export function retryAfterSeconds(header: string | null): number | null {
  const value = header?.trim() ?? "";
  return /^\d+$/.test(value) ? Number(value) : null;
}

export function signInWaitFor(error: unknown): number | null {
  if (!(error instanceof AuthRequestError) || error.status !== 429) return null;
  return error.retryAfterSeconds != null && error.retryAfterSeconds > 0 ? error.retryAfterSeconds : null;
}

export function tooManySignInsMessage(seconds: number): string {
  const minutes = Math.max(1, Math.ceil(seconds / 60));
  return `Too many sign in attempts. Try again in ${minutes} ${minutes === 1 ? "minute" : "minutes"}.`;
}

export function isEmailTaken(error: unknown): boolean {
  return error instanceof AuthRequestError && error.status === 409;
}
