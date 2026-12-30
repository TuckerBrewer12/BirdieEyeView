import { Card } from "@/brand/components/Card";
import { CoursePreview } from "@/brand/components/CoursePreview";
import { courseSummaryFrom } from "@/domain/course";
import { populatedCourses } from "@/testing/fixtures/courses";

const [halfMoonBay, blueRock, pebbleBeach] = populatedCourses.map(courseSummaryFrom);

export default function CoursePreviewPreview() {
  return (
    <Card className="gap-0 divide-y divide-border py-0">
      <CoursePreview
        course={{ ...halfMoonBay, record: halfMoonBay.record && { ...halfMoonBay.record, lastPlayed: "2026-06-15" } }}
        records={[{ kind: "most-played", value: 2 }]}
        onClick={() => {}}
      />
      <CoursePreview course={blueRock} onClick={() => {}} />
      <CoursePreview course={{ ...pebbleBeach, location: null }} onClick={() => {}} />
    </Card>
  );
}
