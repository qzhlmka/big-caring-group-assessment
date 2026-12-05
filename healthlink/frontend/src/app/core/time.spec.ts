import { dayLabel, formatTime, formatWhen, groupByDay } from './time';

// 2026-12-05 06:10 UTC = 14:10 in Kuala Lumpur, whatever the test machine's TZ.
const NOW = new Date('2026-12-05T06:10:00Z');

describe('clinic time formatting', () => {
  it('formats in Malaysia time, not device time', () => {
    expect(formatTime('2026-12-05T07:30:00Z')).toBe('3:30 PM');
  });

  it('labels today and tomorrow by the clinic calendar day', () => {
    expect(dayLabel('2026-12-05T07:30:00Z', NOW)).toBe('Today');
    // 23:30 UTC on the 5th is already the 6th in KL
    expect(dayLabel('2026-12-05T23:30:00Z', NOW)).toBe('Tomorrow');
    expect(dayLabel('2026-12-07T02:00:00Z', NOW)).toBe('Mon 7 Dec');
  });

  it('formatWhen uses full dates beyond yesterday/tomorrow', () => {
    expect(formatWhen('2026-12-05T07:30:00Z', NOW)).toBe('Today, 3:30 PM');
    expect(formatWhen('2026-11-25T02:00:00Z', NOW)).toBe('25 Nov 2026, 10:00 AM');
  });

  it('groups consecutive slots by day', () => {
    const groups = groupByDay(
      ['2026-12-05T13:00:00Z', '2026-12-05T13:30:00Z', '2026-12-06T01:00:00Z'], NOW);
    expect(groups.map((g) => [g.label, g.slots.length])).toEqual([['Today', 2], ['Tomorrow', 1]]);
  });
});
