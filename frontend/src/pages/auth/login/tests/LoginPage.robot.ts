import { test as base, expect } from "../../../../testing/playwright";
import { ForgotPasswordRobot } from "../../forgot-password/tests/ForgotPasswordPage.robot";
import { AuthScreenRobot, type AuthSeed } from "../../tests/AuthScreen.robot";

export class LoginRobot extends AuthScreenRobot {
  async open(seed: AuthSeed = {}): Promise<this> {
    await this.visit("/login", "Sign in", seed);
    return this;
  }

  async arriveWith(state: { email?: string; flash?: string }, seed: AuthSeed = {}): Promise<this> {
    await this.visitWithState("/login", "Sign in", state, seed);
    return this;
  }

  async typePassword(password: string): Promise<this> {
    await this.fill("Password", password);
    return this;
  }

  async arriveFrom(path: string, seed: AuthSeed = {}): Promise<this> {
    await this.visit(path, "Sign in", seed);
    return this;
  }

  async seesSignedInAt(path: string): Promise<this> {
    await expect
      .poll(() => {
        const url = new URL(this.page.url());
        return `${url.pathname}${url.search}${url.hash}`;
      })
      .toBe(path);
    await expect(this.page.getByRole("heading", { name: "Sign in" })).toHaveCount(0);
    return this;
  }

  async signIn(email: string, password: string): Promise<this> {
    await this.fill("Email", email);
    await this.typePassword(password);
    await this.tap("Sign in");
    return this;
  }

  async revealPassword(): Promise<this> {
    await this.tap("Show password");
    return this;
  }

  async tapResend(): Promise<this> {
    await this.tap("Resend verification email");
    return this;
  }

  async seesPasswordShown(): Promise<this> {
    await expect(this.page.getByLabel("Password", { exact: true })).toHaveAttribute("type", "text");
    return this;
  }

  async seesFieldsMarkedWrong(wrong: boolean): Promise<this> {
    for (const label of ["Email", "Password"]) {
      const field = this.page.getByLabel(label, { exact: true });
      if (wrong) {
        await expect(field).toHaveAttribute("aria-invalid", "true");
        await expect(field).toHaveAccessibleDescription(/\S/);
      } else {
        await expect(field).not.toHaveAttribute("aria-invalid", "true");
      }
    }
    return this;
  }

  async tapForgot(): Promise<ForgotPasswordRobot> {
    await this.tap("Forgot?");
    await this.isAt("/forgot-password");
    return new ForgotPasswordRobot(this.page);
  }

  async seesSignInHeld(): Promise<this> {
    await expect(this.page.getByRole("button", { name: "Sign in", exact: true })).toBeDisabled();
    return this;
  }

  async doesNotSeeAnError(): Promise<this> {
    await expect(this.page.getByRole("alert")).toHaveCount(0);
    return this;
  }

  async doesNotSeeResend(): Promise<this> {
    await expect(this.page.getByRole("button", { name: "Resend verification email" })).toHaveCount(0);
    return this;
  }

  async isSignedIn(): Promise<this> {
    await this.isAt("/");
    await expect(this.page.getByRole("heading", { name: "Sign in" })).toHaveCount(0);
    return this;
  }
}

export const test = base.extend<{ login: LoginRobot }>({
  login: async ({ page }, provide) => {
    await provide(new LoginRobot(page));
  },
});
