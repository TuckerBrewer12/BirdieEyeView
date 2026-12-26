import { TriangleAlert } from "lucide-react";
import { Button, EmptyCard } from "@/brand";

export function CrashedPage() {
  return (
    <div role="alert" className="flex min-h-svh items-center justify-center bg-background p-5">
      <EmptyCard
        icon={<TriangleAlert />}
        title="Something went wrong"
        action={<Button onClick={() => window.location.reload()}>Reload</Button>}
        className="w-full max-w-95"
      >
        This page didn’t load. Reload to try again.
      </EmptyCard>
    </div>
  );
}
