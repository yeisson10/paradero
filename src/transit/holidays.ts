/**
 * Colombia's public holidays (Ley 51 de 1983, "Ley Emiliani"): six fixed dates, seven that move
 * to the next Monday, and five tied to Easter. Pure date math, no network, so the server can
 * tell a Sunday service from an everyday one without asking anyone.
 */

const DAY_MS = 24 * 60 * 60 * 1000;

/** Easter Sunday (Gregorian), as a UTC date: the anonymous algorithm (Meeus/Jones/Butcher). */
function easter(year: number): Date {
  const a = year % 19;
  const b = Math.floor(year / 100);
  const c = year % 100;
  const d = Math.floor(b / 4);
  const e = b % 4;
  const f = Math.floor((b + 8) / 25);
  const g = Math.floor((b - f + 1) / 3);
  const h = (19 * a + b - d - g + 15) % 30;
  const i = Math.floor(c / 4);
  const k = c % 4;
  const l = (32 + 2 * e + 2 * i - h - k) % 7;
  const m = Math.floor((a + 11 * h + 22 * l) / 451);
  const month = Math.floor((h + l - 7 * m + 114) / 31);
  const day = ((h + l - 7 * m + 114) % 31) + 1;
  return new Date(Date.UTC(year, month - 1, day));
}

function nextMonday(date: Date): Date {
  const shift = (8 - date.getUTCDay()) % 7;
  return new Date(date.getTime() + shift * DAY_MS);
}

function key(date: Date): string {
  return date.toISOString().slice(0, 10);
}

const cache = new Map<number, Set<string>>();

/** Every holiday of a year, as "yyyy-mm-dd". */
export function holidays(year: number): Set<string> {
  const known = cache.get(year);
  if (known) return known;
  const on = (month: number, day: number) => new Date(Date.UTC(year, month - 1, day));
  const fromEaster = (days: number) => new Date(easter(year).getTime() + days * DAY_MS);
  const dates = [
    // Fixed.
    on(1, 1), on(5, 1), on(7, 20), on(8, 7), on(12, 8), on(12, 25),
    // Moved to the following Monday.
    ...[on(1, 6), on(3, 19), on(6, 29), on(8, 15), on(10, 12), on(11, 1), on(11, 11)].map(nextMonday),
    // Holy Thursday and Good Friday, then Ascension, Corpus Christi and Sacred Heart moved to Monday.
    fromEaster(-3), fromEaster(-2), fromEaster(43), fromEaster(64), fromEaster(71),
  ];
  const set = new Set(dates.map(key));
  cache.set(year, set);
  return set;
}

const WEEKDAYS = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"] as const;
export type Weekday = (typeof WEEKDAYS)[number];

/** Today in Bogotá: its weekday, and whether it is a holiday. */
export function bogotaToday(now: Date = new Date()): { date: string; weekday: Weekday; holiday: boolean } {
  // Bogotá is UTC-5 all year (no daylight saving time).
  const local = new Date(now.getTime() - 5 * 60 * 60 * 1000);
  const date = key(local);
  return { date, weekday: WEEKDAYS[local.getUTCDay()], holiday: holidays(local.getUTCFullYear()).has(date) };
}
