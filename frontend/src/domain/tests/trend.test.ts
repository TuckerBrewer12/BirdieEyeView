import { describe, expect, it } from "vitest";
import { populatedDashboard } from "@/testing/fixtures/dashboard";
import { NO_COUNTS } from "@/testing/fixtures/scoreCounts";
import { formatPercent } from "../format";
import { averageLine, handicapPointsFrom, moveOf, trendPointsFrom } from "../trend";

describe("trendPointsFrom", () => {
  it("joins each round's score with the handicap after it", () => {
    const [first, second] = trendPointsFrom(populatedDashboard);
    expect(first).toEqual({
      roundIndex: 1,
      score: 85,
      toPar: 13,
      par: 72,
      rollingAverage: 85,
      handicapIndex: 14,
      courseName: "Scanned Scorecard",
      differentialStatus: "out",
      inWindow: true,
    });
    expect(second.differentialStatus).toBe("counting");
  });

  it("pairs by round id when the handicap trend's round numbers run ahead", () => {
    const trends = {
      score_trend: [
        { round_index: 1, round_id: "a", total_score: 80, to_par: 8, par: 72, course_name: null, holes: 18, rolling_average: 80, score_counts: NO_COUNTS },
      ],
      handicap_trend: [{
        round_index: 21,
        round_id: "a",
        handicap_index: 12.1,
        differential: 9.4,
        used_in_hi: false,
        hi_threshold: 8.2,
        differential_status: "close" as const,
        in_window: true,
      }],
    };
    expect(trendPointsFrom(trends)[0]).toMatchObject({ handicapIndex: 12.1, differentialStatus: "close" });
  });

  it("is empty before the trends load", () => {
    expect(trendPointsFrom(null)).toEqual([]);
    expect(handicapPointsFrom(null)).toEqual([]);
  });
});

const scoreRow = (round_index: number, round_id: string, total_score: number) => ({
  round_index, round_id, total_score, to_par: total_score - 72, par: 72, course_name: `Course ${round_id}`,
  holes: 18, rolling_average: total_score, score_counts: NO_COUNTS,
});

const handicapRow = (round_index: number, round_id: string, handicap_index: number, differential_status: "counting" | "unrated") => ({
  round_index, round_id, handicap_index, differential: null, used_in_hi: null, hi_threshold: null, differential_status, in_window: true,
});

describe("trends with a nine between 18s", () => {
  const interleaved = {
    score_trend: [scoreRow(1, "a", 80), scoreRow(2, "b", 78), scoreRow(3, "d", 76)],
    handicap_trend: [
      handicapRow(1, "a", 6.0, "counting"), handicapRow(2, "b", 5.0, "counting"),
      handicapRow(3, "nine", 5.0, "unrated"), handicapRow(4, "d", 4.0, "counting"),
    ],
  };

  it("keeps the last 18 on its own index in the score-led points", () => {
    expect(trendPointsFrom(interleaved).at(-1)).toMatchObject({ score: 76, handicapIndex: 4.0, differentialStatus: "counting" });
  });

  it("plots every handicap row once, each with its own round's score", () => {
    const points = handicapPointsFrom(interleaved);
    expect(points.map((p) => [p.roundIndex, p.handicapIndex, p.score])).toEqual([[1, 6.0, 80], [2, 5.0, 78], [3, 5.0, null], [4, 4.0, 76]]);
    expect(points.at(-1)).toMatchObject({ courseName: "Course d", differentialStatus: "counting" });
  });

  it("pairs by round when the two windows start on different rounds", () => {
    const shifted = { score_trend: [scoreRow(1, "b", 78), scoreRow(2, "d", 76)], handicap_trend: interleaved.handicap_trend };
    expect(trendPointsFrom(shifted).map((p) => p.handicapIndex)).toEqual([5.0, 4.0]);
    expect(handicapPointsFrom(shifted).map((p) => p.score)).toEqual([null, 78, null, 76]);
  });
});

describe("averageLine", () => {
  it("labels the average, in the trend's own figures", () => {
    expect(averageLine(75)).toEqual({ value: 75, label: "Avg 75.0" });
    expect(averageLine(41.6, formatPercent)).toEqual({ value: 41.6, label: "Avg 42%" });
    expect(averageLine(null)).toBeNull();
  });
});

describe("moveOf", () => {
  it("gives the way a figure moved and how far, unsigned, and nothing for no move", () => {
    expect(moveOf(-1.64)).toEqual({ direction: "down", amount: "1.6" });
    expect(moveOf(3, String)).toEqual({ direction: "up", amount: "3" });
    expect(moveOf(0)).toEqual({ direction: null, amount: "" });
    expect(moveOf(null)).toEqual({ direction: null, amount: "" });
  });
});
