import type { ReactElement } from "react";
import { CircleAlert, CircleCheck } from "lucide-react";
import { Alert, AlertAction, AlertDescription } from "@/brand";

interface AuthNoticeProps {
  tone: "success" | "error";
  children: string | null;
  id?: string;
  action?: ReactElement | null;
}

export function AuthNotice({ tone, children, id, action }: AuthNoticeProps) {
  if (!children) return null;
  const success = tone === "success";

  return (
    <Alert tone={success ? "success" : "danger"}>
      {success ? <CircleCheck /> : <CircleAlert />}
      <AlertDescription id={id}>{children}</AlertDescription>
      {action != null && <AlertAction>{action}</AlertAction>}
    </Alert>
  );
}
