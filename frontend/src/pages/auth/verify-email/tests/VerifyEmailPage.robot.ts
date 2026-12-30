import { test as base, expect } from "../../../../testing/playwright";
import { AuthScreenRobot, type AuthSeed } from "../../tests/AuthScreen.robot";

export const VERIFY_TOKEN = "verify-token-from-email";

export class VerifyEmailRobot extends AuthScreenRobot {
  async open(token: string | null = VERIFY_TOKEN, seed: AuthSeed = {}): Promise<this> {
    const path = token == null ? "/verify-email" : `/verify-email?token=${token}`;
    let heading = token === VERIFY_TOKEN ? "You’re all set" : "Link expired";
    if (seed.authErrors?.["verify-email"] !== undefined) heading = "Email verification";
    await this.visit(path, heading, { verifyTokens: [VERIFY_TOKEN], ...seed });
    return this;
  }

  async continueIntoApp(): Promise<this> {
    await this.tap("Continue");
    await this.isAt("/");
    await expect(this.page.getByRole("heading", { name: "Sign in" })).toHaveCount(0);
    return this;
  }

  async askForNewLink(): Promise<this> {
    await this.tap("Send a new link");
    await this.isAt("/verify-pending");
    await this.seesHeading("Verify your email");
    return this;
  }
}

export const test = base.extend<{ verifyEmail: VerifyEmailRobot }>({
  verifyEmail: async ({ page }, provide) => {
    await provide(new VerifyEmailRobot(page));
  },
});
