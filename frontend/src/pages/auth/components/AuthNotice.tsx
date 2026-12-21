import { CircleAlert, CircleCheck } from "lucide-react";
import { Link } from "react-router-dom";
import { Alert, AlertDescription } from "@/brand";

interface AuthNoticeLink {
  label: string;
  to: string;
  state?: unknown;
}

interface AuthNoticeProps {
  tone: "success" | "error";
  children: string | null;
  id?: string;
  link?: AuthNoticeLink | null;
}

export function AuthNotice({ tone, children, id, link }: AuthNoticeProps) {
  if (!children) return null;
  const success = tone === "success";

  return (
    <Alert tone={success ? "success" : "danger"}>
      {success ? <CircleCheck /> : <CircleAlert />}
      <AlertDescription id={id}>
        {children}
        {link && (
          <>
            {" "}
            <Link to={link.to} state={link.state} className="font-semibold">
              {link.label}
            </Link>
          </>
        )}
      </AlertDescription>
    </Alert>
  );
}
