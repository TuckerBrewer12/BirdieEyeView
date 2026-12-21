import { AuthRequestError, type AuthActions, type SessionCheck } from "../../pages/auth/authActions";

export const AUTH_MESSAGES = {
  registered: "Account created. Check your email to verify your account before signing in.",
  verificationSent: "If this account exists, a verification email has been sent.",
  verified: "Email verified. You can now sign in.",
  resetSent: "If this account exists, a password reset link has been sent.",
  passwordReset: "Password has been reset. You can now sign in.",
  badCredentials: "Invalid email or password",
  unverified: "Email not verified. Please verify your email before signing in.",
  emailTaken: "An account with this email already exists",
  badVerifyToken: "Invalid or expired verification token",
  badResetToken: "Invalid or expired reset token",
  tooManyLogins: "Too many login attempts. Please try again shortly.",
} as const;

type Call = keyof Omit<AuthActions, "refreshSession">;

export class FakeAuth implements AuthActions {
  readonly logins: { email: string; password: string }[] = [];
  readonly registrations: { name: string; email: string; password: string }[] = [];
  readonly resends: string[] = [];
  readonly verifiedTokens: string[] = [];
  readonly resetRequests: string[] = [];
  readonly resets: { token: string; password: string }[] = [];
  sessionChecks = 0;

  readonly errors: Partial<Record<Call, Error>> = {};
  session: SessionCheck | null = null;
  private held = new Set<Call>();
  private waiting: (() => void)[] = [];

  hold(call: Call): this {
    this.held.add(call);
    return this;
  }

  release(): void {
    this.held.clear();
    for (const resume of this.waiting.splice(0)) resume();
  }

  fail(call: Call, message: string, reply: { status?: number; retryAfterSeconds?: number } = {}): this {
    this.errors[call] = reply.status
      ? new AuthRequestError(message, reply.status, reply.retryAfterSeconds ?? null)
      : new Error(message);
    return this;
  }

  private async answer<T>(call: Call, value: T): Promise<T> {
    if (this.held.has(call)) {
      await new Promise<void>((resume) => this.waiting.push(resume));
    }
    const error = this.errors[call];
    if (error) throw error;
    return value;
  }

  login = async (email: string, password: string): Promise<void> => {
    this.logins.push({ email, password });
    return this.answer("login", undefined);
  };

  register = async (name: string, email: string, password: string): Promise<string> => {
    this.registrations.push({ name, email, password });
    return this.answer("register", AUTH_MESSAGES.registered);
  };

  resendVerification = async (email: string): Promise<string> => {
    this.resends.push(email);
    return this.answer("resendVerification", AUTH_MESSAGES.verificationSent);
  };

  verifyEmail = async (token: string): Promise<string> => {
    this.verifiedTokens.push(token);
    return this.answer("verifyEmail", AUTH_MESSAGES.verified);
  };

  forgotPassword = async (email: string): Promise<string> => {
    this.resetRequests.push(email);
    return this.answer("forgotPassword", AUTH_MESSAGES.resetSent);
  };

  resetPassword = async (token: string, newPassword: string): Promise<string> => {
    this.resets.push({ token, password: newPassword });
    return this.answer("resetPassword", AUTH_MESSAGES.passwordReset);
  };

  refreshSession = async (): Promise<SessionCheck | null> => {
    this.sessionChecks += 1;
    return this.session;
  };
}
