/**
 * Smoke-test friendly time buckets (mirrors friendlyTime.ts).
 * Run: node --test src/lib/friendlyTime.test.mjs
 */
import assert from "node:assert/strict";
import { describe, it } from "node:test";

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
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
];
const MS_DAY = 24 * 60 * 60 * 1000;
const MS_WEEK = 7 * MS_DAY;
const MS_HALF_YEAR = 183 * MS_DAY;

function pad2(n) {
  return n < 10 ? `0${n}` : String(n);
}
function startOfLocalDay(d) {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate());
}

function formatFriendlyTime(iso, now = new Date()) {
  if (!iso) return "";
  const then = new Date(iso);
  if (Number.isNaN(then.getTime())) return "";
  const hhmm = `${pad2(then.getHours())}:${pad2(then.getMinutes())}`;
  const todayStart = startOfLocalDay(now);
  const thenStart = startOfLocalDay(then);
  if (thenStart.getTime() === todayStart.getTime()) return hhmm;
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

describe("formatFriendlyTime", () => {
  const now = new Date(2026, 5, 15, 12, 0, 0); // Mon Jun 15 2026 local

  it("today → HH:mm", () => {
    const t = new Date(2026, 5, 15, 14, 32, 0);
    assert.equal(formatFriendlyTime(t.toISOString(), now), "14:32");
  });

  it("within week → Wed HH:mm", () => {
    const t = new Date(2026, 5, 10, 9, 5, 0); // Wed
    assert.equal(formatFriendlyTime(t.toISOString(), now), "Wed 09:05");
  });

  it("within half year → Mon D, HH:mm", () => {
    const t = new Date(2026, 2, 12, 8, 0, 0); // Mar 12
    assert.equal(formatFriendlyTime(t.toISOString(), now), "Mar 12, 08:00");
  });

  it("older → includes year", () => {
    const t = new Date(2024, 2, 12, 8, 0, 0);
    assert.equal(
      formatFriendlyTime(t.toISOString(), now),
      "Mar 12, 2024, 08:00"
    );
  });
});
