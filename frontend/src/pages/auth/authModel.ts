import { AuthRequestError } from "./authActions";

const MIN_PASSWORD_LENGTH = 8;
const MINUTE_MS = 60_000;
const MOMENT_MS = 10_000;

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

export function retryAfterSeconds(header: string | null): number | null {
  const value = header?.trim();
  return value && /^\d+$/.test(value) ? Number(value) : null;
}

export function lockoutSeconds(error: unknown): number | null {
  if (!(error instanceof AuthRequestError) || error.status !== 429) return null;
  return error.retryAfterSeconds != null && error.retryAfterSeconds > 0 ? error.retryAfterSeconds : null;
}

export function isRateLimited(error: unknown): boolean {
  return error instanceof AuthRequestError && error.status === 429;
}

export function isEmailTaken(error: unknown): boolean {
  return error instanceof AuthRequestError && error.status === 409;
}

export function lockoutMessage(msLeft: number): string {
  const minutes = Math.ceil(msLeft / MINUTE_MS);
  const wait = msLeft <= MOMENT_MS ? "a moment" : minutes === 1 ? "1 minute" : `${minutes} minutes`;
  return `Too many sign in attempts. Try again in ${wait}.`;
}

export function msUntilLockoutMessageChanges(msLeft: number): number {
  if (msLeft <= MOMENT_MS) return msLeft;
  if (msLeft <= MINUTE_MS) return msLeft - MOMENT_MS;
  return msLeft - (Math.ceil(msLeft / MINUTE_MS) - 1) * MINUTE_MS;
}
