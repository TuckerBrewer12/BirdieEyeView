import { afterEach, describe, expect, it, vi } from "vitest";
import { dayParts, formatDay, formatDayShort, formatWeekday, isoDay, parseDay } from "../date";

describe("the test timezone", () => {
  it("is behind UTC, so a date read as UTC midnight would land on the day before", () => {
    expect(Intl.DateTimeFormat().resolvedOptions().timeZone).toBe("America/Los_Angeles");
    expect(new Date("2026-06-15").getDate()).toBe(14);
  });
});

describe("parseDay", () => {
  it("reads a date-only string as that calendar day", () => {
    const day = parseDay("2026-06-15");
    expect(day && isoDay(day)).toBe("2026-06-15");
  });

  it("reads the server's midnight date-time as the same day", () => {
    const day = parseDay("2026-06-15T00:00:00");
    expect(day && isoDay(day)).toBe("2026-06-15");
  });

  it("reads the career events' year/month/day", () => {
    const day = parseDay("2026/5/8");
    expect(day && isoDay(day)).toBe("2026-05-08");
  });

  it("reads a moment with an offset as the viewer's day", () => {
    const day = parseDay("2026-06-15T03:00:00Z");
    expect(day && isoDay(day)).toBe("2026-06-14");
  });

  it("is null for a missing, unreadable or impossible date", () => {
    expect(parseDay(null)).toBeNull();
    expect(parseDay(undefined)).toBeNull();
    expect(parseDay("")).toBeNull();
    expect(parseDay("not a date")).toBeNull();
    expect(parseDay("May 8")).toBeNull();
    expect(parseDay("2026-02-31")).toBeNull();
  });
});

describe("isoDay", () => {
  it("writes the local calendar day, not the UTC one", () => {
    expect(isoDay(new Date(2026, 5, 14, 20))).toBe("2026-06-14");
  });
});

describe("formatWeekday", () => {
  it("reads weekday · month day · year", () => {
    expect(formatWeekday("2026-06-15")).toBe("Mon, Jun 15, 2026");
    expect(formatWeekday("2026-06-15T00:00:00")).toBe("Mon, Jun 15, 2026");
  });

  it("drops the year when asked", () => {
    expect(formatWeekday(new Date(2026, 5, 15, 9), { year: false })).toBe("Mon, Jun 15");
  });

  it("is null for a missing or unparseable date", () => {
    expect(formatWeekday(null)).toBeNull();
    expect(formatWeekday("not a date")).toBeNull();
    expect(formatWeekday(new Date(Number.NaN))).toBeNull();
  });
});

describe("formatDayShort", () => {
  it("reads month day", () => {
    expect(formatDayShort("2026-06-15")).toBe("Jun 15");
  });

  it("is null for a missing or unparseable date", () => {
    expect(formatDayShort(null)).toBeNull();
    expect(formatDayShort("not a date")).toBeNull();
  });
});

describe("formatDay", () => {
  it("reads month day, year", () => {
    expect(formatDay("2026-06-15")).toBe("Jun 15, 2026");
    expect(formatDay("2026/5/25")).toBe("May 25, 2026");
  });

  it("is null for a missing or unparseable date", () => {
    expect(formatDay(null)).toBeNull();
    expect(formatDay("not a date")).toBeNull();
  });
});

describe("dayParts", () => {
  it("splits into calendar-tile parts", () => {
    expect(dayParts("2026-06-15")).toEqual({ month: "JUN", day: "15", year: "'26" });
  });

  it("is null for a missing or unparseable date", () => {
    expect(dayParts(null)).toBeNull();
    expect(dayParts("not a date")).toBeNull();
  });
});

describe("date formatters", () => {
  const Native = Intl.DateTimeFormat;

  afterEach(() => {
    Intl.DateTimeFormat = Native;
    vi.resetModules();
    process.env.TZ = "America/Los_Angeles";
  });

  it("are built on first use and then reused", async () => {
    let built = 0;
    Intl.DateTimeFormat = new Proxy(Native, {
      construct(target, args) {
        built += 1;
        return Reflect.construct(target, args) as Intl.DateTimeFormat;
      },
    });
    vi.resetModules();
    const fresh = await import("../date");
    expect(built).toBe(0);

    for (let day = 10; day < 30; day += 1) {
      expect(fresh.formatDayShort(`2026-06-${day}`)).toBe(`Jun ${day}`);
    }
    expect(built).toBe(1);
  });

  it("keep the calendar day after the golfer flies across the date line", () => {
    expect(formatDayShort("2026-06-15")).toBe("Jun 15");
    process.env.TZ = "Pacific/Auckland";
    expect(new Date(2026, 5, 15, 12).toISOString()).toBe("2026-06-15T00:00:00.000Z");
    expect(formatDayShort("2026-06-15")).toBe("Jun 15");
  });

  it("write every day as toLocaleDateString does", () => {
    for (let day = new Date(2023, 0, 1, 12); day.getFullYear() < 2025; day.setDate(day.getDate() + 1)) {
      const native = (options: Intl.DateTimeFormatOptions) => day.toLocaleDateString("en-US", options);
      expect(formatDayShort(isoDay(day))).toBe(native({ month: "short", day: "numeric" }));
      expect(formatDay(isoDay(day))).toBe(native({ month: "short", day: "numeric", year: "numeric" }));
      expect(formatWeekday(isoDay(day))).toBe(
        native({ weekday: "short", month: "short", day: "numeric", year: "numeric" }),
      );
    }
  });
});
