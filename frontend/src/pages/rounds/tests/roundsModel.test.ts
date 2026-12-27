import { describe, it, expect } from "vitest";
import type { RoundFormat } from "@/domain";
import { ALL_COURSES, SCOPE_OPTIONS, courseOptions, filterRounds, type ListedRound, type RoundsQuery } from "../roundsModel";

function round(
  course: string | null,
  toPar: number | null,
  date = "2026-01-01",
  bestRank: number | null = null,
  worstRank: number | null = null,
  format: RoundFormat | null = 18,
): ListedRound {
  return { course: course == null ? null : { name: course }, toPar, date, bestRank, worstRank, format };
}

const query = (over: Partial<RoundsQuery> = {}): RoundsQuery => ({
  scope: "all",
  holes: "all",
  course: ALL_COURSES,
  search: "",
  sort: "newest",
  ...over,
});

describe("filterRounds", () => {
  it("matches the search anywhere in the course name, ignoring case", () => {
    const rounds = [round("Blue Rock", 8), round("Half Moon Bay", 13), round("Rock Creek", 18)];
    expect(filterRounds(rounds, query({ search: "ROCK", sort: "course" })).map((r) => r.course?.name)).toEqual([
      "Blue Rock",
      "Rock Creek",
    ]);
  });

  it("applies the search inside the course picked", () => {
    const rounds = [round("Blue Rock", 8), round("Half Moon Bay", 13)];
    expect(filterRounds(rounds, query({ course: "Half Moon Bay", search: "rock" }))).toEqual([]);
  });

  it("orders newest and oldest by date", () => {
    const rounds = [round("A", 0, "2026-02-01"), round("B", 0, "2026-03-01"), round("C", 0, "2026-01-01")];
    expect(filterRounds(rounds, query({ sort: "newest" })).map((r) => r.course?.name)).toEqual(["B", "A", "C"]);
    expect(filterRounds(rounds, query({ sort: "oldest" })).map((r) => r.course?.name)).toEqual(["C", "A", "B"]);
  });

  it("Worst score follows the server's order, the 18s ahead of the nines, unplaced rounds last", () => {
    const rounds = [round("A", null), round("Nine", 20, undefined, 1, 1, 9), round("B", 18, undefined, 2, 1), round("C", 8, undefined, 1, 2)];
    expect(filterRounds(rounds, query({ sort: "worst" })).map((r) => r.course?.name)).toEqual(["B", "C", "Nine", "A"]);
  });

  it("Best score follows the server's order, the 18s ahead of the nines, unplaced rounds last", () => {
    const rounds = [round("A", 13, undefined, 2), round("Nine", 2, undefined, 1, null, 9), round("B", 2, undefined, 1), round("C", null)];
    expect(filterRounds(rounds, query({ sort: "best" })).map((r) => r.course?.name)).toEqual(["B", "A", "Nine", "C"]);
  });

  it("18 holes and 9 holes keep only rounds of that format", () => {
    const rounds = [round("Full", 8), round("Nine", 3, undefined, null, null, 9), round("Unknown", null, undefined, null, null, null)];
    expect(filterRounds(rounds, query({ holes: "18" })).map((r) => r.course?.name)).toEqual(["Full"]);
    expect(filterRounds(rounds, query({ holes: "9" })).map((r) => r.course?.name)).toEqual(["Nine"]);
    expect(filterRounds(rounds, query({ holes: "all" }))).toHaveLength(3);
  });

  it("Best score under 9 holes orders the nines by their rank among nines", () => {
    const rounds = [round("Slow", 9, undefined, 2, 1, 9), round("Full", 2, undefined, 1, 1), round("Quick", 1, undefined, 1, 2, 9)];
    expect(filterRounds(rounds, query({ holes: "9", sort: "best" })).map((r) => r.course?.name)).toEqual(["Quick", "Slow"]);
  });

  it("Last 20 keeps the twenty most recent rounds at the course picked, however they arrive", () => {
    const rounds = [
      ...Array.from({ length: 25 }, (_, i) => round("Home", 8, `2026-01-${String(i + 1).padStart(2, "0")}`)),
      round("Away", 8, "2026-02-01"),
    ];
    const kept = filterRounds(rounds, query({ scope: "last20", course: "Home" }));
    expect(kept).toHaveLength(20);
    expect(kept.at(-1)?.date).toBe("2026-01-06");
  });

  it("does not reorder the list it was given", () => {
    const rounds = [round("A", 18, undefined, 2, 1), round("B", 8, undefined, 1, 2)];
    filterRounds(rounds, query({ sort: "worst" }));
    expect(rounds.map((r) => r.toPar)).toEqual([18, 8]);
  });
});

describe("SCOPE_OPTIONS", () => {
  it("is All and Last 20, the best rounds being a sort", () => {
    expect(SCOPE_OPTIONS.map((option) => option.label)).toEqual(["All", "Last 20"]);
  });
});

describe("courseOptions", () => {
  it("offers All courses, then every course, the most played first", () => {
    const rounds = [
      ...["c", "b", "a"].flatMap((name, i) => Array.from({ length: i + 1 }, () => round(name, 8))),
      round(null, 8),
    ];
    expect(courseOptions(rounds)).toEqual([
      { value: ALL_COURSES, label: "All courses" },
      { value: "a", label: "A" },
      { value: "b", label: "B" },
      { value: "c", label: "C" },
    ]);
  });
});
