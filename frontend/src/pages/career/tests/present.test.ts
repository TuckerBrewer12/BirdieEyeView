import { describe, expect, it } from "vitest";
import { sampleCareer } from "@/testing/fixtures/career";
import {
  MILESTONE_GROUP_LABEL,
  eventDetail,
  fromPeak,
  holesLabel,
  milestoneKey,
  milestoneLabel,
  newRecordsNote,
  profileAxes,
  recordValue,
  scoreMixAriaLabel,
  scoreMixFigures,
  scoreMixNote,
  totalsTitle,
  windowLabel,
} from "../present";

describe("career present", () => {
  it("names the windows, with the server's span for the last year", () => {
    expect(windowLabel("lifetime", 365)).toBe("Lifetime");
    expect(windowLabel("one_year", 365)).toBe("Last 365 days");
    expect(totalsTitle("lifetime")).toBe("Career totals");
    expect(totalsTitle("one_year")).toBe("Year totals");
  });

  it("words each score in the mix with its count and share", () => {
    const mix = sampleCareer.windows.lifetime.scoreMix;
    const figures = scoreMixFigures(mix);
    expect(figures[0]).toMatchObject({ kind: "birdie", label: "Birdies", count: "23", share: "5%" });
    expect(figures.map((figure) => figure.label)).toEqual(["Birdies", "Pars", "Bogeys", "Doubles", "Triples"]);
    expect(scoreMixAriaLabel(figures.slice(0, 2))).toBe("Score mix: 23 birdies, 5%; 183 pars, 42%");
    expect(holesLabel(432)).toBe("432 holes");
  });

  it("says the score mix is lifetime only when the picker shows another window", () => {
    const mix = sampleCareer.windows.lifetime.scoreMix;
    expect(scoreMixNote(mix, "lifetime")).toBeNull();
    expect(scoreMixNote(mix, "one_year")).toBe("Score mix is lifetime, across 432 holes");
  });

  it("words each kind of milestone", () => {
    const off = { achieved: false, roundId: null };
    expect(milestoneLabel({ kind: "score-break", threshold: 80, ...off })).toBe("Break 80");
    expect(milestoneLabel({ kind: "putt-break", threshold: 30, ...off })).toBe("Break 30 putts");
    expect(milestoneLabel({ kind: "gir-break", threshold: 9, ...off })).toBe("9/18 GIR");
    expect(milestoneLabel({ kind: "under-par", ...off })).toBe("Round under par");
    expect(milestoneLabel({ kind: "first-eagle", ...off })).toBe("First eagle");
    expect(milestoneLabel({ kind: "hole-in-one", ...off })).toBe("Hole-in-One");
  });

  it("names the milestone tabs", () => {
    expect(MILESTONE_GROUP_LABEL).toEqual({ scoring: "Score", putting: "Putting", gir: "GIR" });
  });

  it("says how far the index has come down from its peak, and nothing at the peak", () => {
    expect(fromPeak(7.1, 10)).toBe("2.9 from peak");
    expect(fromPeak(-2, 1)).toBe("3.0 from peak");
    expect(fromPeak(7.1, 7.1)).toBeNull();
    expect(fromPeak(null, 10)).toBeNull();
    expect(fromPeak(7.1, null)).toBeNull();
  });

  it("keys a threshold milestone by its threshold", () => {
    expect(milestoneKey({ kind: "score-break", threshold: 80, achieved: true, roundId: null })).toBe("score-break-80");
    expect(milestoneKey({ kind: "first-eagle", achieved: false, roundId: null })).toBe("first-eagle");
  });

  it("says where and when a record was set", () => {
    expect(eventDetail({ date: "2026/5/25", course: "Presidio Golf Course", roundId: null })).toBe(
      "May 25, 2026 · Presidio Golf Course",
    );
    expect(eventDetail({ date: "someday", course: "Presidio Golf Course", roundId: null })).toBe(
      "someday · Presidio Golf Course",
    );
    expect(eventDetail(null)).toBeNull();
  });

  it("dashes a record no round has set", () => {
    expect(recordValue(75)).toBe("75");
    expect(recordValue(null)).toBe("—");
  });

  it("counts the year's new records", () => {
    expect(newRecordsNote(7, 365)).toBe("7 new personal records in the last 365 days.");
    expect(newRecordsNote(1, 365)).toBe("1 new personal record in the last 365 days.");
  });

  it("labels each radar spoke with the golfer's own figure", () => {
    const axes = profileAxes(sampleCareer.profile);
    expect(axes[0]).toEqual({ label: "GIR", value: 33.1, valueLabel: "33%" });
    expect(axes.every((axis) => axis.benchmark === undefined)).toBe(true);
  });
});
