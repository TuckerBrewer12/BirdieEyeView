import { Trophy } from "lucide-react";
import { Button } from "@/brand/components/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/brand/components/Card";
import { EmptyCard, EmptyNote } from "@/brand/components/EmptyNote";

export default function EmptyNotePreview() {
  return (
    <div className="flex flex-col gap-4">
      <Card>
        <CardHeader>
          <CardTitle>Handicap Index Trend</CardTitle>
        </CardHeader>
        <CardContent>
          <EmptyNote>No rounds in the last 365 days.</EmptyNote>
        </CardContent>
      </Card>
      <EmptyCard icon={<Trophy />} title="No rounds yet" action={<Button>Scan a scorecard</Button>}>
        Play some rounds to start your career record.
      </EmptyCard>
    </div>
  );
}
