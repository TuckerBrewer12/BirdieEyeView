import type { Ref } from "react";
import { ChevronRight } from "lucide-react";
import { cn } from "@/brand/cn";
import { RowButton } from "@/brand/components/Button";
import { RecordBadges } from "@/brand/components/RecordBadges";
import { TeeSwatch } from "@/brand/components/TeeSwatch";
import { formatCourseName, type CourseSummary } from "@/domain/course";
import { formatDayShort } from "@/domain/date";
import { formatOneDecimal, pluralize } from "@/domain/format";
import type { RecordMark } from "@/domain/records";

interface CoursePreviewProps {
  ref?: Ref<HTMLDivElement>;
  course: CourseSummary;
  records?: readonly RecordMark[];
  onClick?: () => void;
  focused?: boolean;
}

const NOT_PLAYED = "Not played yet";

function TeeDots({ tees, className }: { tees: string[]; className?: string }) {
  if (tees.length === 0) return <span className={className} />;
  return (
    <span
      role="img"
      aria-label={`${pluralize(tees.length, "tee")}: ${tees.join(", ")}`}
      className={cn("flex items-center gap-1 lg:gap-1.5", className)}
    >
      {tees.map((tee) => (
        <TeeSwatch key={tee} color={tee} className="size-3.5 rounded-full lg:size-icon-md" />
      ))}
    </span>
  );
}

function lastPlayedLine(course: CourseSummary): string | null {
  if (!course.record) return NOT_PLAYED;
  const day = formatDayShort(course.record.lastPlayed);
  return day ? `Last played ${day}` : null;
}

export function CoursePreview({ ref, course, records = [], onClick, focused = false }: CoursePreviewProps) {
  const name = formatCourseName(course.name);
  const { record } = course;
  const facts = [
    course.par != null ? `Par ${course.par}` : null,
    course.holeCount > 0 ? pluralize(course.holeCount, "hole") : null,
  ].filter(Boolean);
  const lastPlayed = lastPlayedLine(course);

  return (
    <div
      ref={ref}
      data-slot="course-preview"
      className={cn(
        "relative grid grid-cols-preview-phone items-center gap-x-3 gap-y-2 px-4 py-page-phone transition-colors lg:min-h-30 lg:grid-cols-course-row lg:gap-x-6 lg:gap-y-0 lg:px-7 lg:py-6",
        onClick && "hover:bg-muted/half",
        focused && "ring-2 ring-ring ring-inset",
      )}
    >
      <span className="flex min-w-0 flex-col gap-1 lg:gap-1.5">
        <span className="flex min-w-0 items-center gap-2 lg:gap-3">
          <RowButton
            onClick={onClick}
            disabled={!onClick}
            className={cn(
              "min-w-0 truncate text-lg font-semibold text-foreground outline-none after:absolute after:inset-0 focus-visible:after:ring-2 focus-visible:after:ring-ring focus-visible:after:ring-inset lg:text-xl",
              onClick ? "cursor-pointer" : "cursor-default",
            )}
          >
            {name}
          </RowButton>
          <RecordBadges records={records} />
        </span>
        {(course.location || facts.length > 0) && (
          <span className="truncate text-sm text-foreground-secondary lg:text-body-lg">
            {course.location}
            {facts.length > 0 && (
              <span className="hidden lg:inline">
                {course.location && " · "}
                {facts.join(" · ")}
              </span>
            )}
          </span>
        )}
        {lastPlayed && <span className="hidden text-sm text-muted-foreground lg:inline">{lastPlayed}</span>}
      </span>

      <TeeDots tees={course.tees} className="col-start-1 row-start-2 lg:col-start-2 lg:row-start-1" />

      <span className="col-start-2 row-span-2 row-start-1 flex shrink-0 flex-col items-end text-right lg:col-start-3 lg:row-span-1">
        {record ? (
          <>
            <span className="flex items-baseline gap-1.5">
              <span className="text-title leading-7 font-bold text-foreground lg:text-heading lg:leading-tight">
                {formatOneDecimal(record.scoringAverage)}
              </span>
              <span className="hidden text-body-lg text-muted-foreground lg:inline">avg</span>
            </span>
            <span className="text-body text-foreground-secondary lg:hidden">
              avg · {pluralize(record.roundsPlayed, "round")}
            </span>
            <span className="hidden text-body-lg text-foreground-secondary lg:inline">
              {pluralize(record.roundsPlayed, "round")}
              {record.bestScore != null && ` · best ${record.bestScore}`}
            </span>
          </>
        ) : (
          <span className="text-sm text-muted-foreground lg:text-body-lg">{NOT_PLAYED}</span>
        )}
      </span>

      <ChevronRight aria-hidden className="hidden size-4 shrink-0 text-muted-foreground lg:col-start-4 lg:block" />
    </div>
  );
}
