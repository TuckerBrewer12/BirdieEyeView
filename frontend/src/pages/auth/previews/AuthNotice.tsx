import { AuthNotice } from "../components/AuthNotice";

export default function AuthNoticePreview() {
  return (
    <>
      <AuthNotice tone="success">
        If this account exists, a password reset link has been sent.
      </AuthNotice>
      <AuthNotice tone="error">Invalid email or password</AuthNotice>
      <AuthNotice tone="error" link={{ label: "Reset password", to: "/forgot-password" }}>
        An account with this email already exists
      </AuthNotice>
      <AuthNotice tone="error">{null}</AuthNotice>
    </>
  );
}
