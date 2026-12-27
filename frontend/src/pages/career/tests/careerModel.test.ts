import { describe, expect, it } from "vitest";
import { sampleAnalyticsAYearOn } from "@/testing/fakes/analyticsResponses";
import { sampleGolfer } from "@/testing/fixtures/sampleGolfer";
import type { AnalyticsDto } from "@/types/api";
import { careerFrom, type Milestone } from "../model";

const dto = sampleGolfer.analytics;
const achievements = dto.notable_achievements;

function withAchievements(changes: Partial<AnalyticsDto["notable_achievements"]>): AnalyticsDto {
  return { ...dto, notable_achievements: { ...achievements, ...changes } };
}

const labelOf = (m: Milestone) => ("threshold" in m ? `${m.kind}:${m.threshold}` : m.kind);

describe("careerFrom", () => {
  const career = careerFrom(dto);

  it("takes the headline figures from the server", () => {
    expect(career).toMatchObject({ roundCount: 24, holesPlayed: 432, handicapIndex: 7.1, windowDays: 365 });
  });

  it("pairs the handicap trend round by round with the server's differential status", () => {
    expect(career.windows.lifetime.handicapTrend).toHaveLength(dto.handicap_trend.length);
    expect(career.windows.lifetime.handicapTrend.at(-1)).toMatchObject({ handicapIndex: 7.1, differentialStatus: "counting" });
  });

  it("keeps every round's own handicap when a nine has no score row", () => {
    const nineAt = dto.handicap_trend.length - 2;
    const nineId = dto.handicap_trend[nineAt].round_id;
    const trend = careerFrom({ ...dto, score_trend: dto.score_trend.filter((row) => row.round_id !== nineId) })
      .windows.lifetime.handicapTrend;
    expect(trend.map((point) => point.handicapIndex)).toEqual(dto.handicap_trend.map((row) => row.handicap_index));
    expect(trend[nineAt].score).toBeNull();
    expect(trend.at(-1)).toMatchObject({ handicapIndex: 7.1, differentialStatus: "counting" });
  });

  it("keeps only the radar axes the golfer has figures for", () => {
    expect(career.profile.map((entry) => entry.axis)).toEqual(["GIR", "Scrambling", "Putting", "Par 3s", "Par 4s", "Par 5s"]);
    expect(career.profile.every((entry) => entry.hasData)).toBe(true);
  });

  it("counts each score over a lifetime from the server's totals, with its share of the holes", () => {
    const mix = career.windows.lifetime.scoreMix;
    expect(mix.window).toBe("lifetime");
    expect(mix.holes).toBe(432);
    expect(mix.rows.map((row) => [row.kind, row.count])).toEqual([
      ["birdie", 23],
      ["par", 183],
      ["bogey", 171],
      ["double", 51],
      ["triple", 4],
    ]);
    const share = (kind: string) => mix.rows.find((row) => row.kind === kind)?.share;
    expect(share("par")).toBeCloseTo(dto.score_mix.par, 1);
    expect(share("birdie")).toBeCloseTo(dto.score_mix.birdie, 1);
  });

  it("keeps the lifetime score mix in the last year, since the server counts no pars or bogeys for it", () => {
    expect(career.windows.one_year.scoreMix).toEqual(career.windows.lifetime.scoreMix);
  });

  it("lists each record with the round it was set in", () => {
    const lowest = career.windows.lifetime.records.find((record) => record.kind === "lowest-round");
    expect(lowest).toEqual({
      kind: "lowest-round",
      value: 75,
      event: {
        date: "2026/5/25",
        course: "Presidio Golf Course",
        roundId: achievements.scoring_records_events.lifetime.lowest_round!.round_id,
      },
    });
    expect(career.windows.one_year.records.map((record) => record.kind)).toEqual(
      career.windows.lifetime.records.map((record) => record.kind),
    );
  });

  it("counts rounds, GIR, 3-putts and hole-in-ones in each window", () => {
    const later = careerFrom(sampleAnalyticsAYearOn);
    expect(later.windows.lifetime.totals).toEqual([
      { kind: "rounds", value: 24 },
      { kind: "gir", value: 143 },
      { kind: "three-putts", value: 57 },
    ]);
    expect(later.windows.one_year.totals).toEqual([
      { kind: "rounds", value: 16 },
      { kind: "gir", value: 108 },
      { kind: "three-putts", value: 38 },
    ]);
    expect(later.windows.one_year.holeInOnes).toBe(0);
  });

  it("folds albatrosses into eagles and leaves out scores nobody made", () => {
    const lifetime = achievements.career_totals.lifetime;
    const mix = careerFrom(
      withAchievements({
        career_totals: {
          ...achievements.career_totals,
          lifetime: { ...lifetime, total_eagles: 2, total_albatrosses: 1, total_quad_bogeys_plus: 0 },
        },
      }),
    ).windows.lifetime.scoreMix;
    expect(mix.rows[0]).toMatchObject({ kind: "eagle", count: 3 });
    expect(mix.rows.map((row) => row.kind)).not.toContain("quad");
  });

  it("reads a round under par where the server places it: after breaking 75 and before 70 on par 72", () => {
    const labels = career.windows.lifetime.scoring.map(labelOf);
    expect(labels.slice(labels.indexOf("score-break:75"), labels.indexOf("score-break:70") + 1)).toEqual([
      "score-break:75",
      "under-par",
      "score-break:70",
    ]);
    expect(labels.slice(-2)).toEqual(["first-eagle", "hole-in-one"]);
  });

  it("moves a round under par after breaking 70 for a golfer who plays par 70", () => {
    const lifetime = achievements.round_milestones.lifetime;
    const labels = careerFrom(
      withAchievements({
        round_milestones: { ...achievements.round_milestones, lifetime: { ...lifetime, under_par_position: 9 } },
      }),
    ).windows.lifetime.scoring.map(labelOf);
    expect(labels.slice(labels.indexOf("score-break:70"), labels.indexOf("score-break:65") + 1)).toEqual([
      "score-break:70",
      "under-par",
      "score-break:65",
    ]);
  });

  it("marks a score break reached, with the round it fell in", () => {
    const break80 = career.windows.lifetime.scoring.find((m) => labelOf(m) === "score-break:80");
    expect(break80).toMatchObject({ achieved: true, roundId: "024547fc-f399-501c-bb61-ea2dfe649c5d" });
    expect(career.windows.lifetime.scoring.find((m) => labelOf(m) === "score-break:75")?.achieved).toBe(false);
  });

  it("lists the last year's score milestones the server says were first reached in it", () => {
    const year = career.windows.one_year;
    expect(year.newRecords).toBe(7);
    expect(year.scoring.map(labelOf)).toEqual([120, 110, 100, 95, 90, 85, 80].map((n) => `score-break:${n}`));
    expect(year.scoring.every((m) => m.achieved)).toBe(true);
  });

  it("counts the first eagle and a round under par in the last year when the server says they fell in it", () => {
    const lifetime = achievements.round_milestones.lifetime;
    const event = { course: "Presidio Golf Course", date: "2026/5/1", round_id: "eagle-round" };
    const career = careerFrom(
      withAchievements({
        round_milestones: {
          ...achievements.round_milestones,
          lifetime: {
            ...lifetime,
            score_breaks: lifetime.score_breaks.map((row) => ({ ...row, achievement: null })),
            first_eagle: { ...event, in_window: true },
            first_round_under_par: { ...event, round_id: "under-par-round", score: 71, in_window: true },
            first_hole_in_one: { ...event, round_id: "ace-round", in_window: false },
          },
        },
      }),
    );
    expect(career.windows.one_year.scoring).toEqual([
      { kind: "under-par", achieved: true, roundId: "under-par-round" },
      { kind: "first-eagle", achieved: true, roundId: "eagle-round" },
    ]);
    expect(career.windows.lifetime.scoring.find((m) => m.kind === "hole-in-one")).toEqual({
      kind: "hole-in-one",
      achieved: true,
      roundId: "ace-round",
    });
  });

  it("counts a putt or GIR break in the last year only when the server says it was first reached in it", () => {
    const later = careerFrom(sampleAnalyticsAYearOn);
    const reached = (c: typeof later, group: "putting" | "gir") =>
      c.windows.one_year[group].filter((m) => m.achieved).map(labelOf);

    expect(reached(career, "putting")).toHaveLength(6);
    expect(reached(later, "putting")).toEqual([]);
    expect(reached(later, "gir")).toEqual(["gir-break:9"]);
    expect(later.windows.lifetime.gir.filter((m) => m.achieved)).toHaveLength(3);
    expect(later.windows.one_year.scoring.map(labelOf)).toEqual(["score-break:80"]);
    expect(later.windows.one_year.newRecords).toBe(1);
  });

  it("lists the 9-hole records with the round each nine was played in", () => {
    const records = career.windows.lifetime.nineHoles.records;
    expect(records.map((record) => record.kind)).toEqual(["lowest-nine", "most-birdies", "most-gir", "fewest-putts"]);
    expect(records[0]).toEqual({
      kind: "lowest-nine",
      value: 36,
      event: {
        date: "2026/5/8",
        course: "Presidio Golf Course",
        roundId: achievements.nine_holes.records_events.lifetime.lowest_nine!.round_id,
      },
    });
  });

  it("takes the last year's 9-hole records from the server's one-year figures", () => {
    const later = careerFrom(sampleAnalyticsAYearOn);
    const fewestPutts = (w: "lifetime" | "one_year") =>
      later.windows[w].nineHoles.records.find((record) => record.kind === "fewest-putts")?.value;
    expect([fewestPutts("lifetime"), fewestPutts("one_year")]).toEqual([13, 14]);
  });

  it("reads a nine under par where the server places it, with no eagle or ace among the 9-hole milestones", () => {
    const labels = career.windows.lifetime.nineHoles.scoring.map(labelOf);
    expect(labels).toEqual([
      ...[60, 55, 50, 45, 42, 40, 38].map((n) => `score-break:${n}`),
      "nine-under-par",
      "score-break:35",
    ]);
  });

  it("counts a 9-hole milestone in the last year only when the server says it was first reached in it", () => {
    const later = careerFrom(sampleAnalyticsAYearOn);
    const reachedIn = (group: "putting" | "gir") =>
      later.windows.one_year.nineHoles[group].filter((m) => m.achieved).map(labelOf);
    expect(later.windows.one_year.nineHoles.scoring.map(labelOf)).toEqual(["score-break:38"]);
    expect(later.windows.one_year.nineHoles.newRecords).toBe(1);
    expect(later.windows.lifetime.nineHoles.newRecords).toBeNull();
    expect(reachedIn("putting")).toEqual([]);
    expect(reachedIn("gir")).toEqual(["nine-gir-break:5"]);
  });

  it("takes the year's new 9-hole records from the server's 9-hole count, not the 18-hole one", () => {
    const nines = achievements.nine_holes;
    const changed = careerFrom(
      withAchievements({
        nine_holes: {
          ...nines,
          milestones: {
            ...nines.milestones,
            one_year: { new_personal_records_achieved: ["break_38", "break_35"], new_personal_records_achieved_count: 2 },
          },
        },
      }),
    );
    expect(changed.windows.one_year.nineHoles.newRecords).toBe(2);
    expect(changed.windows.one_year.newRecords).toBe(7);
  });

  it("counts 9-hole greens out of nine", () => {
    expect(career.windows.lifetime.nineHoles.gir.map(labelOf)).toEqual(
      [3, 5, 7, 9].map((n) => `nine-gir-break:${n}`),
    );
  });

  it("narrows the handicap trend to the rounds the server marks as in the last year", () => {
    const later = careerFrom(sampleAnalyticsAYearOn);
    expect(career.windows.one_year.handicapTrend).toHaveLength(24);
    expect(later.windows.lifetime.handicapTrend).toHaveLength(24);
    expect(later.windows.one_year.handicapTrend).toHaveLength(later.windows.one_year.totals[0].value);
    expect(later.windows.one_year.handicapTrend.every((point) => point.inWindow)).toBe(true);
  });
});
