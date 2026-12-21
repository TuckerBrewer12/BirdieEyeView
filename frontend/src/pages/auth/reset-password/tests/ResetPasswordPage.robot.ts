import { test as base, expect } from "../../../../testing/playwright";
import { AuthScreenRobot, type AuthSeed } from "../../tests/AuthScreen.robot";

export const RESET_TOKEN = "reset-token-from-email";

export class ResetPasswordRobot extends AuthScreenRobot {
  async open(token: string | null = RESET_TOKEN, seed: AuthSeed = {}): Promise<this> {
    const path = token == null ? "/reset-password" : `/reset-password?token=${token}`;
    await this.visit(path, token == null ? "Link expired" : "New password", { resetTokens: [RESET_TOKEN], ...seed });
    return this;
  }

  async choose(password: string, confirm = password): Promise<this> {
    await this.fill("New password", password);
    await this.fill("Confirm password", confirm);
    await this.tap("Save password");
    return this;
  }

  async seesNoPasswordForm(): Promise<this> {
    await expect(this.page.getByLabel("New password", { exact: true })).toHaveCount(0);
    return this;
  }

  async askForNewLink(): Promise<this> {
    await this.tap("Send a new link");
    return this;
  }

  async continueToSignIn(): Promise<this> {
    await this.tap("Continue to sign in");
    return this;
  }
}

export const test = base.extend<{ reset: ResetPasswordRobot }>({
  reset: async ({ page }, provide) => {
    await provide(new ResetPasswordRobot(page));
  },
});
