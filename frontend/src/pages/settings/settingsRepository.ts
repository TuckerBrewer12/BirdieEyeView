import { readPreference, writePreference } from "@/data/devicePreferences";
import { userRepository, type UserRepository } from "@/data/userRepository";
import { courseSummaryFrom } from "@/domain/course";
import { api } from "@/lib/api";
import { coursesRepository, type CoursesRepository } from "@/pages/courses/coursesRepository";
import type { CourseSearchRepository } from "@/pages/rounds/roundsRepository";
import type { DevicePreferences } from "./model";

const UPDATES_PREF_KEY = "settings_get_updates";

export interface SettingsRepository
  extends UserRepository, CourseSearchRepository, Pick<CoursesRepository, "getCourse"> {
  readDevicePreferences(): DevicePreferences;
  saveDevicePreferences(preferences: DevicePreferences): void;
}

export function devicePreferencesFrom(getUpdates: string | null): DevicePreferences {
  return { getUpdates: getUpdates !== "false" };
}

export const settingsRepository: SettingsRepository = {
  ...userRepository,
  getCourse: (courseId) => coursesRepository.getCourse(courseId),
  searchCourses: async (query, userId) => (await api.searchCourses(query, userId)).map(courseSummaryFrom),
  readDevicePreferences: () => devicePreferencesFrom(readPreference(UPDATES_PREF_KEY)),
  saveDevicePreferences: ({ getUpdates }) => {
    writePreference(UPDATES_PREF_KEY, String(getUpdates));
  },
};
