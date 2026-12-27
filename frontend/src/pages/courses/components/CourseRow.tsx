import { useNavigate } from "react-router-dom";
import { CoursePreview } from "@/brand";
import type { CourseSummary } from "@/domain/course";
import type { RecordMark } from "@/domain/records";
import { useRestingInView } from "@/lib/useRestingInView";

interface CourseRowProps {
  course: CourseSummary;
  records: readonly RecordMark[];
  onRest: (courseId: string) => void;
}

export function CourseRow({ course, records, onRest }: CourseRowProps) {
  const navigate = useNavigate();
  const row = useRestingInView<HTMLDivElement>(() => onRest(course.id));
  return <CoursePreview ref={row} course={course} records={records} onClick={() => void navigate(`/courses/${course.id}`)} />;
}
