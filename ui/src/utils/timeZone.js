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
