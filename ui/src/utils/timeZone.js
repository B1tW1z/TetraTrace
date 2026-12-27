// TetraTrace — b1tw1z:3
// Time zone used to show timestamps. Stored in the user settings (TimeZone).
// The server keeps everything in UTC; only the display changes.
import dayjs from "dayjs";
import utc from "dayjs/plugin/utc";
import timezone from "dayjs/plugin/timezone";

dayjs.extend(utc);
dayjs.extend(timezone);

export const TIME_ZONES = [
  { value: "Asia/Kolkata", short: "IST", title: "IST (India, UTC+05:30)" },
  { value: "UTC", short: "UTC", title: "UTC" },
  { value: "local", short: "Local", title: "This computer's time zone" },
];

export function zoneName(zone) {
  return zone === "local" ? dayjs.tz.guess() : zone || "UTC";
}

export function shortLabel(zone) {
  const known = TIME_ZONES.find((z) => z.value === zone);
  if (known && zone !== "local") return known.short;
  // Local: show the offset, e.g. UTC+05:30
  return "UTC" + dayjs().tz(zoneName(zone)).format("Z");
}

/** "2026-11-23 19:47 IST" in the chosen zone. */
export function formatInZone(value, zone, withSeconds = false) {
  if (!value) return "";
  const shown = dayjs.utc(value).tz(zoneName(zone));
  return shown.format(withSeconds ? "YYYY-MM-DD HH:mm:ss" : "YYYY-MM-DD HH:mm") + " " + shortLabel(zone);
}

/** Next zone in the toggle order. */
export function nextZone(zone) {
  const index = TIME_ZONES.findIndex((z) => z.value === zone);
  return TIME_ZONES[(index + 1) % TIME_ZONES.length].value;
}

/**
 * TetraTrace — b1tw1z:3: the sign-in lockout message says "(until 08:12 UTC)"; show that time in
 * the user's zone instead, e.g. "(until 13:42 IST)". `now` is for tests.
 */
export function localizeUtcClock(text, zone, now = new Date()) {
  if (!text || !zone || zone === "UTC") return text;
  return String(text).replace(/until (\d{1,2}):(\d{2}) UTC/, (match, hh, mm) => {
    let at = dayjs.utc(now).hour(Number(hh)).minute(Number(mm)).second(0).millisecond(0);
    if (at.isBefore(dayjs.utc(now).subtract(12, "hour"))) at = at.add(1, "day"); // past midnight UTC
    return `until ${at.tz(zoneName(zone)).format("HH:mm")} ${shortLabel(zone)}`;
  });
}
