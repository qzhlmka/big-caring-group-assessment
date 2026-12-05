/** All times are shown in clinic time (Malaysia, UTC+8), whatever the
 * viewer's device timezone, because doctor hours are defined there. */
export const CLINIC_TZ = 'Asia/Kuala_Lumpur';

const dayKeyFmt = new Intl.DateTimeFormat('en-CA', {
  timeZone: CLINIC_TZ, year: 'numeric', month: '2-digit', day: '2-digit',
});
const timeFmt = new Intl.DateTimeFormat('en-MY', {
  timeZone: CLINIC_TZ, hour: 'numeric', minute: '2-digit', hour12: true,
});
const dateFmt = new Intl.DateTimeFormat('en-GB', {
  timeZone: CLINIC_TZ, day: '2-digit', month: 'short', year: 'numeric',
});
const weekdayFmt = new Intl.DateTimeFormat('en-GB', {
  timeZone: CLINIC_TZ, weekday: 'short', day: 'numeric', month: 'short',
});

function dayKey(d: Date): string {
  return dayKeyFmt.format(d);
}

function dayOffset(iso: string, now: Date): number {
  const a = Date.parse(dayKey(new Date(iso)));
  const b = Date.parse(dayKey(now));
  return Math.round((a - b) / 86_400_000);
}

export function formatTime(iso: string): string {
  return timeFmt.format(new Date(iso)).replace(/\s?(am|pm)$/i, (m) => m.toUpperCase());
}

/** 'Today', 'Tomorrow', or 'Mon 7 Dec'. */
export function dayLabel(iso: string, now = new Date()): string {
  const off = dayOffset(iso, now);
  if (off === 0) return 'Today';
  if (off === 1) return 'Tomorrow';
  if (off === -1) return 'Yesterday';
  return weekdayFmt.format(new Date(iso));
}

/** 'Today, 3:30 PM' near now; '08 Sep 2026, 10:00 AM' otherwise. */
export function formatWhen(iso: string, now = new Date()): string {
  const off = dayOffset(iso, now);
  const day = Math.abs(off) <= 1 ? dayLabel(iso, now) : dateFmt.format(new Date(iso));
  return `${day}, ${formatTime(iso)}`;
}

export function groupByDay(slots: string[], now = new Date()): { label: string; slots: string[] }[] {
  const groups: { label: string; slots: string[] }[] = [];
  for (const s of slots) {
    const label = dayLabel(s, now);
    const last = groups[groups.length - 1];
    if (last?.label === label) last.slots.push(s);
    else groups.push({ label, slots: [s] });
  }
  return groups;
}
