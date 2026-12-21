import type { ReactElement } from "react";
import { Link } from "react-router-dom";
import { AuthCard, Button } from "@/brand";

interface LinkExpiredProps {
  description: string;
  newLinkTo: string;
  footer: ReactElement;
}

export function LinkExpired({ description, newLinkTo, footer }: LinkExpiredProps) {
  return (
    <AuthCard title="Link expired" description={description} footer={footer}>
      <Button size="lg" nativeButton={false} render={<Link to={newLinkTo} />}>
        Send a new link
      </Button>
    </AuthCard>
  );
}
