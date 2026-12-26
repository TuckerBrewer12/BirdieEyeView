import { describe, expect, it } from "vitest";
import { populatedNines, populatedRounds } from "@/testing/fixtures/rounds";
import { Round } from "../round";
import { mostPlayedCourse, roundRecords } from "../records";

const rounds = populatedRounds.map(Round.fromSummary);

describe("roundRecords", () => {
  it("gives each record to the round that holds it", () => {
    const records = roundRecords(rounds);
    expect(records.get("round-3")).toEqual([
      { kind: "lowest-score", value: 69 },
      { kind: "fewest-putts", value: 28 },
    ]);
    expect(records.get("round-4")).toEqual([
      { kind: "highest-score", value: 85 },
      { kind: "most-putts", value: 36 },
    ]);
    expect(records.has("round-1")).toBe(false);
  });

  it("never compares a nine with full rounds", () => {
    const nines = populatedNines.map(Round.fromSummary);
    expect(roundRecords([...nines, ...rounds])).toEqual(roundRecords(rounds));
    expect(roundRecords(nines).size).toBe(0);
  });

  it("skips figures a round doesn't have", () => {
    const noPutts = rounds.map((round) => ({ ...round, putts: null }));
    const kinds = [...roundRecords(noPutts).values()].flat().map((record) => record.kind);
    expect(kinds).toEqual(["lowest-score", "highest-score"]);
  });
});

describe("mostPlayedCourse", () => {
  it("picks the saved course with the most rounds, leaving unlinked rounds out", () => {
    expect(mostPlayedCourse(rounds)).toEqual({ courseId: "course-hmb", mark: { kind: "most-played", value: 2 } });
  });

  it("has nothing to say with no rounds", () => {
    expect(mostPlayedCourse([])).toBeNull();
  });
});
