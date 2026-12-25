import { describe, expect, it } from "vitest";
import { devicePreferencesFrom } from "../settingsRepository";
import { formChanged, userChangesFrom, type SettingsForm } from "../model";

describe("devicePreferencesFrom", () => {
  it("defaults to getting updates", () => {
    expect(devicePreferencesFrom(null)).toEqual({ getUpdates: true });
  });

  it("reads the stored choice", () => {
    expect(devicePreferencesFrom("false")).toEqual({ getUpdates: false });
    expect(devicePreferencesFrom("true")).toEqual({ getUpdates: true });
  });
});

const saved: SettingsForm = {
  handicapInput: "12",
  homeCourse: { id: "course-1", name: "Pebble Beach" },
  getUpdates: true,
};

describe("formChanged", () => {
  it("compares the home course by id, not name", () => {
    expect(formChanged({ ...saved, homeCourse: { id: "course-1", name: null } }, saved)).toBe(false);
    expect(formChanged({ ...saved, homeCourse: null }, saved)).toBe(true);
  });

  it("notices each field", () => {
    expect(formChanged({ ...saved, handicapInput: "11" }, saved)).toBe(true);
    expect(formChanged({ ...saved, getUpdates: false }, saved)).toBe(true);
  });
});

describe("userChangesFrom", () => {
  it("sends only the fields that changed", () => {
    expect(userChangesFrom({ ...saved, handicapInput: "11" }, saved)).toEqual({ handicap: 11 });
    expect(userChangesFrom({ ...saved, homeCourse: { id: "course-2", name: null } }, saved)).toEqual({
      home_course_id: "course-2",
    });
    expect(userChangesFrom({ ...saved, getUpdates: false }, saved)).toEqual({});
  });

  it("sends a cleared field as null", () => {
    expect(userChangesFrom({ ...saved, handicapInput: "" }, saved)).toEqual({ handicap: null });
    expect(userChangesFrom({ ...saved, homeCourse: null }, saved)).toEqual({ home_course_id: null });
  });

  it("does not send the same handicap typed another way", () => {
    expect(userChangesFrom({ ...saved, handicapInput: "12.0" }, saved)).toEqual({});
  });
});
