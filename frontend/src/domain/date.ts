const DAY_PATTERN = /^(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:[T ](.*))?$/;
const OFFSET_PATTERN = /(?:Z|[+-]\d{2}(?::?\d{2})?)$/i;

function localNoon(year: number, monthIndex: number, day: number): Date {
  return new Date(year, monthIndex, day, 12);
}

export function parseDay(value: string | null | undefined): Date | null {
  if (!value) return null;
  const match = DAY_PATTERN.exec(value.trim());
  if (!match) return null;
  const [, year, month, day, time] = match;
  if (time && OFFSET_PATTERN.test(time)) {
    const moment = new Date(value);
    if (Number.isNaN(moment.getTime())) return null;
    return localNoon(moment.getFullYear(), moment.getMonth(), moment.getDate());
  }
  const parsed = localNoon(Number(year), Number(month) - 1, Number(day));
  return parsed.getMonth() === Number(month) - 1 && parsed.getDate() === Number(day) ? parsed : null;
}

type DayInput = string | Date | null | undefined;

function toDay(input: DayInput): Date | null {
  if (input instanceof Date) return Number.isNaN(input.getTime()) ? null : input;
  return parseDay(input);
}

export function isoDay(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function dayFormatter(options: Intl.DateTimeFormatOptions): (day: Date) => string {
  let formatter: Intl.DateTimeFormat | undefined;
  return (day) => {
    formatter ??= new Intl.DateTimeFormat("en-US", { ...options, timeZone: "UTC" });
    return formatter.format(Date.UTC(day.getFullYear(), day.getMonth(), day.getDate()));
  };
}

const month = dayFormatter({ month: "short" });
const monthDay = dayFormatter({ month: "short", day: "numeric" });
const monthDayYear = dayFormatter({ month: "short", day: "numeric", year: "numeric" });
const weekdayMonthDay = dayFormatter({ weekday: "short", month: "short", day: "numeric" });
const weekdayMonthDayYear = dayFormatter({ weekday: "short", month: "short", day: "numeric", year: "numeric" });

export function formatDayShort(input: DayInput): string | null {
  const day = toDay(input);
  return day ? monthDay(day) : null;
}

export function formatDay(input: DayInput): string | null {
  const day = toDay(input);
  return day ? monthDayYear(day) : null;
}

export function formatWeekday(input: DayInput, { year = true }: { year?: boolean } = {}): string | null {
  const day = toDay(input);
  if (!day) return null;
  return year ? weekdayMonthDayYear(day) : weekdayMonthDay(day);
}

export interface DayParts {
  month: string;
  day: string;
  year: string;
}

export function dayParts(input: DayInput): DayParts | null {
  const day = toDay(input);
  if (!day) return null;
  return {
    month: month(day).toUpperCase(),
    day: String(day.getDate()),
    year: `'${String(day.getFullYear()).slice(2)}`,
  };
}
