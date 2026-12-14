/** Format an ISO timestamp for trash labels (local timezone). */

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"] as const;
const MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
] as const;

const MS_DAY = 24 * 60 * 60 * 1000;
const MS_WEEK = 7 * MS_DAY;
const MS_HALF_YEAR = 183 * MS_DAY;

function pad2(n: number): string {
  return n < 10 ? `0${n}` : String(n);
}

function startOfLocalDay(d: Date): Date {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate());
}

/**
 * Friendly local time for trash / UI labels.
 * - Today: `14:32`
 * - Last 7 days (not today): `Wed 14:32`
 * - Within ~6 months: `Mar 12, 14:32`
 * - Older: `Mar 12, 2025, 14:32`
 */
export function formatFriendlyTime(
  iso: string | undefined | null,
  now: Date = new Date()
): string {
  if (!iso) return "";
  const then = new Date(iso);
  if (Number.isNaN(then.getTime())) return "";

  const hhmm = `${pad2(then.getHours())}:${pad2(then.getMinutes())}`;
  const todayStart = startOfLocalDay(now);
  const thenStart = startOfLocalDay(then);

  if (thenStart.getTime() === todayStart.getTime()) {
    return hhmm;
  }

  const age = now.getTime() - then.getTime();
  if (age >= 0 && age < MS_WEEK) {
    return `${WEEKDAYS[then.getDay()]} ${hhmm}`;
  }

  const mon = MONTHS[then.getMonth()];
  const day = then.getDate();
  if (age >= 0 && age < MS_HALF_YEAR) {
    return `${mon} ${day}, ${hhmm}`;
  }

  return `${mon} ${day}, ${then.getFullYear()}, ${hhmm}`;
}

/** Label with optional friendly deleted-at suffix. */
export function trashItemLabel(
  title: string,
  deletedAt?: string | null
): string {
  const friendly = formatFriendlyTime(deletedAt);
  if (!friendly) return title;
  return `${title} · ${friendly}`;
}

/** Parse deleted_at for sorting (missing → 0). */
export function deletedAtMs(iso: string | undefined | null): number {
  if (!iso) return 0;
  const t = Date.parse(iso);
  return Number.isNaN(t) ? 0 : t;
}
