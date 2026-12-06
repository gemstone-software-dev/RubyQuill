/** Format a UTC ISO-8601 timestamp (`…Z`) in the browser's locale timezone. */
export function formatUtcLocal(
  isoUtc: string,
  opts?: Intl.DateTimeFormatOptions
): string {
  const d = new Date(isoUtc);
  if (Number.isNaN(d.getTime())) return isoUtc;
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
    ...opts,
  }).format(d);
}
