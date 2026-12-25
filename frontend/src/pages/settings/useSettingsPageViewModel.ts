import { useCallback, useMemo, useState } from "react";
import { useUpdateUser } from "@/data/useUpdateUser";
import { useUser } from "@/data/useUser";
import { formatHandicapInputValue, parseHandicapInput } from "@/domain/handicap";
import { useCourseSearch } from "@/data/useCourseSearch";
import { messageFrom } from "@/lib/userFacingErrors";
import { courseLabel, type CourseSummary } from "@/domain/course";
import { useCourse } from "@/pages/courses/useCourse";
import { changedFields, formChanged, userChangesFrom, type HomeCourse, type SettingsForm } from "./model";
import { settingsRepository, type SettingsRepository } from "./settingsRepository";

export interface SettingsPageViewModel {
  loading: boolean;
  loadError: string | null;
  retry: () => void;
  friendCode: string | null;
  handicapInput: string;
  handicapError: string | null;
  setHandicapInput: (value: string) => void;
  homeCourse: string | null;
  homeCourseOpen: boolean;
  openHomeCourse: () => void;
  closeHomeCourse: () => void;
  courseQuery: string;
  courseResults: CourseSummary[];
  searchingCourses: boolean;
  setCourseQuery: (query: string) => void;
  pickHomeCourse: (course: CourseSummary) => void;
  clearHomeCourse: () => void;
  getUpdates: boolean;
  setGetUpdates: (on: boolean) => void;
  dirty: boolean;
  canSave: boolean;
  saving: boolean;
  saveError: string | null;
  saved: boolean;
  save: (onSaved?: () => void) => void;
  discard: () => void;
}

export function useSettingsPageViewModel(
  userId: string,
  repository: SettingsRepository = settingsRepository,
): SettingsPageViewModel {
  const { data: user, isPending: loading, error: loadError, refetch } = useUser(userId, repository);
  const homeCourseId = user?.home_course_id ?? null;
  const homeCourse = useCourse(homeCourseId ?? undefined, repository);
  const updateUser = useUpdateUser(userId, repository);
  const courseSearch = useCourseSearch(userId, repository);
  const [device, setDevice] = useState(() => repository.readDevicePreferences());
  const [edits, setEdits] = useState<Partial<SettingsForm>>({});
  const [lastPicked, setLastPicked] = useState<HomeCourse | null>(null);
  const [homeCourseOpen, setHomeCourseOpen] = useState(false);

  const savedCourseName = homeCourse.data?.name ?? (lastPicked?.id === homeCourseId ? lastPicked?.name : null) ?? null;
  const saved = useMemo<SettingsForm>(
    () => ({
      handicapInput: formatHandicapInputValue(user?.handicap),
      homeCourse: homeCourseId ? { id: homeCourseId, name: savedCourseName } : null,
      ...device,
    }),
    [user?.handicap, homeCourseId, savedCourseName, device],
  );
  const form: SettingsForm = { ...saved, ...edits };
  const dirty = user != null && formChanged(form, saved);
  const handicapError = parseHandicapInput(form.handicapInput).error;

  const homeCourseLoading =
    form.homeCourse?.id === homeCourseId && savedCourseName == null && homeCourse.isPending;

  const edit = useCallback(
    (change: Partial<SettingsForm>) => {
      setEdits((prev) => changedFields({ ...saved, ...prev, ...change }, saved));
    },
    [saved],
  );

  const { reset: resetSearch } = courseSearch;
  const pickHomeCourse = useCallback(
    (course: CourseSummary) => {
      const picked = { id: course.id, name: course.name };
      setLastPicked(picked);
      edit({ homeCourse: picked });
      resetSearch();
      setHomeCourseOpen(false);
    },
    [edit, resetSearch],
  );

  const { mutate, reset: resetSave } = updateUser;
  const save = (onSaved?: () => void) => {
    if (handicapError) return;
    const preferences = { getUpdates: form.getUpdates };
    mutate(
      userChangesFrom(form, saved),
      {
        onSuccess: () => {
          repository.saveDevicePreferences(preferences);
          setDevice(preferences);
          setEdits((current) => (current === edits ? {} : current));
          onSaved?.();
        },
      },
    );
  };

  const discard = useCallback(() => {
    setEdits({});
    resetSearch();
    resetSave();
  }, [resetSearch, resetSave]);

  return {
    loading,
    loadError: loadError && !user ? messageFrom(loadError, "Could not load your settings.") : null,
    retry: () => void refetch(),
    friendCode: user?.friend_code || null,
    handicapInput: form.handicapInput,
    handicapError,
    setHandicapInput: (handicapInput) => edit({ handicapInput }),
    homeCourse: homeCourseLoading ? "Loading…" : form.homeCourse && courseLabel(form.homeCourse.name),
    homeCourseOpen,
    openHomeCourse: () => setHomeCourseOpen(true),
    closeHomeCourse: () => {
      setHomeCourseOpen(false);
      resetSearch();
    },
    courseQuery: courseSearch.query,
    courseResults: courseSearch.results,
    searchingCourses: courseSearch.searching,
    setCourseQuery: courseSearch.setQuery,
    pickHomeCourse,
    clearHomeCourse: () => edit({ homeCourse: null }),
    getUpdates: form.getUpdates,
    setGetUpdates: (getUpdates) => edit({ getUpdates }),
    dirty,
    canSave: dirty && handicapError == null && !updateUser.isPending,
    saving: updateUser.isPending,
    saveError: updateUser.error ? messageFrom(updateUser.error, "Could not save your settings.") : null,
    saved: updateUser.isSuccess && !dirty,
    save,
    discard,
  };
}
