import { parseHandicapInput } from "@/domain/handicap";
import type { UserChangesDto } from "@/types/api";

export interface HomeCourse {
  id: string;
  name: string | null;
}

export interface DevicePreferences {
  getUpdates: boolean;
}

export interface SettingsForm extends DevicePreferences {
  handicapInput: string;
  homeCourse: HomeCourse | null;
}

export function changedFields(form: SettingsForm, saved: SettingsForm): Partial<SettingsForm> {
  const changed: Partial<SettingsForm> = {};
  if (form.handicapInput !== saved.handicapInput) changed.handicapInput = form.handicapInput;
  if (form.homeCourse?.id !== saved.homeCourse?.id) changed.homeCourse = form.homeCourse;
  if (form.getUpdates !== saved.getUpdates) changed.getUpdates = form.getUpdates;
  return changed;
}

export function formChanged(form: SettingsForm, saved: SettingsForm): boolean {
  return Object.keys(changedFields(form, saved)).length > 0;
}

export function userChangesFrom(form: SettingsForm, saved: SettingsForm): UserChangesDto {
  const changes: UserChangesDto = {};
  const handicap = parseHandicapInput(form.handicapInput).value;
  if (handicap !== parseHandicapInput(saved.handicapInput).value) changes.handicap = handicap;
  if (form.homeCourse?.id !== saved.homeCourse?.id) changes.home_course_id = form.homeCourse?.id ?? null;
  return changes;
}
