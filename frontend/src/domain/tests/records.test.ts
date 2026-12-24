import { describe, expect, it } from "vitest";
import { populatedRounds } from "@/testing/fixtures/rounds";
import { Round, type RoundSummary } from "../round";
import { ROUNDS_BEFORE_RECORDS, mostPlayedCourse, roundRecords } from "../records";

const [base] = populatedRounds.map(Round.fromSummary);

function round(id: string, day: number, score: number, putts = 32, courseId = `course-${id}`): RoundSummary {
  return {
    ...base,
    id,
    date: `2026-01-${String(day).padStart(2, "0")}T18:00:00.000Z`,
    course: { id: courseId, name: `Course ${id}` },
    score,
    putts,
  };
}

function season(count: number): RoundSummary[] {
  return Array.from({ length: count }, (_, i) => round(`r${i + 1}`, i + 1, 75 + (i % 5), 30 + (i % 4)));
}

function kindsOf(records: Map<string, { kind: string }[]>, id: string): string[] {
  return (records.get(id) ?? []).map((record) => record.kind);
}

describe("roundRecords", () => {
  it("waits for ten rounds", () => {
    expect(ROUNDS_BEFORE_RECORDS).toBe(10);
    const nine = [...season(8), round("low", 20, 68, 25)];
    expect(roundRecords(nine).size).toBe(0);
  });

  it("shows best and worst once there are ten rounds", () => {
    const ten = [...season(8), round("low", 20, 68, 25), round("high", 21, 90, 40)];
    const records = roundRecords(ten);
    expect(records.get("low")).toEqual([
      { kind: "lowest-score", value: 68 },
      { kind: "fewest-putts", value: 25 },
    ]);
    expect(records.get("high")).toEqual([
      { kind: "highest-score", value: 90 },
      { kind: "most-putts", value: 40 },
    ]);
  });

  it("marks the most and fewest greens in regulation", () => {
    const greens = [...season(8), { ...round("most", 20, 76), gir: 14 }, { ...round("fewest", 21, 84), gir: 2 }];
    const records = roundRecords(greens);
    expect(kindsOf(records, "most")).toContain("most-gir");
    expect(kindsOf(records, "fewest")).toContain("fewest-gir");
  });

  it("gives a tie to the most recent round", () => {
    const tied = [round("older", 2, 68), ...season(8), round("newer", 25, 68)];
    expect(kindsOf(roundRecords(tied), "newer")).toContain("lowest-score");
    expect(kindsOf(roundRecords(tied), "older")).not.toContain("lowest-score");
  });

  it("counts nine-hole and unfinished rounds toward the ten, but never gives them a record", () => {
    const nine = { ...round("nine", 26, 38, 15), holes: base.holes.slice(0, 9) };
    const unfinished = {
      ...round("unfinished", 27, 60, 20),
      holes: base.holes.map((hole) => (hole.hole === 18 ? { ...hole, strokes: null } : hole)),
    };
    const records = roundRecords([...season(8), nine, unfinished]);
    expect(records.has("nine")).toBe(false);
    expect(records.has("unfinished")).toBe(false);
    expect([...records.values()].flat().map((record) => record.kind)).toContain("lowest-score");
  });

  it("gives no record for a figure every round shares", () => {
    const even = Array.from({ length: 10 }, (_, i) => round(`e${i}`, i + 1, 72 + (i % 3), 32));
    const kinds = [...roundRecords(even).values()].flat().map((record) => record.kind);
    expect(kinds).not.toContain("fewest-putts");
    expect(kinds).not.toContain("most-putts");
  });
});

describe("mostPlayedCourse", () => {
  it("waits for ten rounds", () => {
    const nine = [...season(7), round("a", 20, 80, 32, "home"), round("b", 21, 80, 32, "home")];
    expect(mostPlayedCourse(nine)).toBeNull();
  });

  it("picks the saved course with the most full rounds, leaving unlinked rounds out", () => {
    const unlinked = { ...round("u1", 22, 80), course: { id: null, name: "Scanned" } };
    const rounds = [...season(7), round("a", 20, 80, 32, "home"), round("b", 21, 80, 32, "home"), unlinked];
    expect(mostPlayedCourse(rounds)).toEqual({ courseId: "home", mark: { kind: "most-played", value: 2 } });
  });

  it("gives a tie to the course played most recently", () => {
    const rounds = [
      ...season(6),
      round("a1", 10, 80, 32, "away"),
      round("a2", 11, 80, 32, "away"),
      round("h1", 12, 80, 32, "home"),
      round("h2", 13, 80, 32, "home"),
    ];
    expect(mostPlayedCourse(rounds)?.courseId).toBe("home");
  });

  it("still names a most played course when every course has the same count", () => {
    const rounds = [
      ...Array.from({ length: 5 }, (_, i) => round(`a${i}`, i + 1, 80, 32, "away")),
      ...Array.from({ length: 5 }, (_, i) => round(`h${i}`, i + 10, 80, 32, "home")),
    ];
    expect(mostPlayedCourse(rounds)).toEqual({ courseId: "home", mark: { kind: "most-played", value: 5 } });
  });
});
