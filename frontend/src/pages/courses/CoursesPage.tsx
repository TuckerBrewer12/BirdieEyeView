import { useNavigate } from "react-router-dom";
import {
  Alert,
  AlertDescription,
  Card,
  Collection,
  CoursePreview,
  PageHeader,
  PageTitle,
  PickerMenu,
  SearchField,
} from "@/brand";
import { pluralize } from "@/domain/format";
import { useCoursesPageViewModel } from "./useCoursesPageViewModel";

interface CoursesPageProps { userId: string; }

export function CoursesPage({ userId }: CoursesPageProps) {
  const navigate = useNavigate();
  const viewModel = useCoursesPageViewModel(userId);

  return (
    <div>
      <PageHeader title="Courses" subtitle={pluralize(viewModel.visibleCourses.length, "course")} revealAt={100} />

      <div className="flex flex-col gap-3.5 pb-6 md:gap-4">
        <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-3.5">
          <div className="flex min-w-0 flex-1 items-baseline gap-2.5">
            <PageTitle>Courses</PageTitle>
            <span data-slot="course-count" className="text-body-lg font-semibold text-muted-foreground">
              {viewModel.visibleCourses.length}
            </span>
          </div>
          <PickerMenu
            aria-label="Sort by"
            label={viewModel.sortLabel}
            value={viewModel.sort}
            options={viewModel.sortOptions}
            onChange={viewModel.selectSort}
            prefix="Sort"
          />
          <SearchField
            placeholder="Search courses"
            aria-label="Search courses"
            value={viewModel.search}
            onChange={viewModel.setSearch}
            loading={viewModel.searching}
            className="basis-full md:w-75 md:flex-none md:basis-auto"
          />
        </div>

        {viewModel.error && (
          <Alert tone="danger">
            <AlertDescription>{viewModel.error}</AlertDescription>
          </Alert>
        )}

        <Card className="gap-0 py-0">
          <Collection
            layout="divided"
            items={viewModel.visibleCourses}
            keyFor={(course) => course.id}
            loading={viewModel.loading}
            loadingLabel="Loading courses..."
            empty={viewModel.showEmpty ? "No courses found." : undefined}
            renderItem={(course) => (
              <CoursePreview
                course={course}
                records={viewModel.recordsFor(course.id)}
                onClick={() => void navigate(`/courses/${course.id}`)}
              />
            )}
          />
        </Card>
      </div>
    </div>
  );
}
