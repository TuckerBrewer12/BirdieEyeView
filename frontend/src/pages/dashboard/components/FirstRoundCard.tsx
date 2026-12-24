import { useId } from "react";
import { Link } from "react-router-dom";
import { ScanLine } from "lucide-react";
import { Button, Card, CardDescription, CardHeader, CardTitle, EmptyIcon } from "@/brand";
import { cn } from "@/brand/cn";
import { FIRST_ROUND } from "../present";

interface FirstRoundCardProps {
  compact?: boolean;
  className?: string;
}

export function FirstRoundCard({ compact = false, className }: FirstRoundCardProps) {
  const titleId = useId();
  return (
    <Card
      data-slot="first-round-card"
      render={<section aria-labelledby={titleId} />}
      corner={compact ? "lead-phone" : "lead"}
      className={cn("gap-2.5", compact ? "px-5 py-6" : "w-full max-w-115 p-5", className)}
    >
      <EmptyIcon className="self-start">
        <ScanLine />
      </EmptyIcon>
      <CardHeader className="min-w-0 gap-1.5 px-0">
        <CardTitle id={titleId} level={2} className="text-lg font-semibold">
          {FIRST_ROUND.title}
        </CardTitle>
        <CardDescription className="text-sm text-foreground-secondary">{FIRST_ROUND.detail}</CardDescription>
      </CardHeader>
      <Button size="lg" className="mt-1 w-full" render={<Link to="/scan" />}>
        {FIRST_ROUND.action}
      </Button>
    </Card>
  );
}
