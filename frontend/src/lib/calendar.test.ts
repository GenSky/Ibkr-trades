import { describe, expect, it } from 'vitest';
import { daysInMonth, monthGrid, toISODate } from './calendar';

describe('toISODate', () => {
  it('pads month and day', () => {
    expect(toISODate(new Date(2026, 0, 5))).toBe('2026-01-05');
    expect(toISODate(new Date(2026, 11, 31))).toBe('2026-12-31');
  });
});

describe('daysInMonth', () => {
  it('handles leap years', () => {
    expect(daysInMonth(2024, 2)).toBe(29);
    expect(daysInMonth(2026, 2)).toBe(28);
    expect(daysInMonth(2000, 2)).toBe(29);
    expect(daysInMonth(1900, 2)).toBe(28);
  });
});

describe('monthGrid', () => {
  it('builds February of a leap year (Feb 2024, starts Thursday, 5 weeks)', () => {
    const weeks = monthGrid(2024, 2);
    expect(weeks).toHaveLength(5);
    for (const week of weeks) expect(week).toHaveLength(7);

    // First cell is Sunday Jan 28, last cell Saturday Mar 2.
    expect(weeks[0]![0]!.date).toBe('2024-01-28');
    expect(weeks[0]![0]!.inMonth).toBe(false);
    expect(weeks[4]![6]!.date).toBe('2024-03-02');
    expect(weeks[4]![6]!.inMonth).toBe(false);

    // Feb 29 exists and is in-month.
    const flat = weeks.flat();
    const feb29 = flat.find((d) => d.date === '2024-02-29');
    expect(feb29).toBeDefined();
    expect(feb29!.inMonth).toBe(true);
    expect(flat.filter((d) => d.inMonth)).toHaveLength(29);
  });

  it('handles a month starting on Sunday and ending on Saturday (Feb 2026, exactly 4 weeks)', () => {
    const weeks = monthGrid(2026, 2);
    expect(weeks).toHaveLength(4);
    const flat = weeks.flat();
    expect(flat).toHaveLength(28);
    expect(flat[0]!.date).toBe('2026-02-01');
    expect(flat[0]!.inMonth).toBe(true);
    expect(flat[27]!.date).toBe('2026-02-28');
    expect(flat[27]!.inMonth).toBe(true);
    // Every cell in-month: no leading or trailing filler.
    expect(flat.every((d) => d.inMonth)).toBe(true);
  });

  it('produces 6 weeks when needed (Aug 2026 starts Saturday, 31 days)', () => {
    const weeks = monthGrid(2026, 8);
    expect(weeks).toHaveLength(6);
    expect(weeks.flat()).toHaveLength(42);
    expect(weeks.flat().filter((d) => d.inMonth)).toHaveLength(31);
    // First in-month cell is the 7th cell (index 6, Saturday).
    expect(weeks[0]![6]!.date).toBe('2026-08-01');
    expect(weeks[0]![5]!.inMonth).toBe(false);
  });

  it('produces 5 weeks for a typical month (Jul 2026 starts Wednesday)', () => {
    const weeks = monthGrid(2026, 7);
    expect(weeks).toHaveLength(5);
    expect(weeks.flat()).toHaveLength(35);
    expect(weeks[0]![3]!.date).toBe('2026-07-01');
    expect(weeks[0]![3]!.inMonth).toBe(true);
    expect(weeks[0]![2]!.inMonth).toBe(false);
  });

  it('always starts weeks on Sunday', () => {
    for (const [y, m] of [
      [2024, 2],
      [2026, 7],
      [2026, 8],
      [2025, 12],
    ] as const) {
      const weeks = monthGrid(y, m);
      const first = weeks[0]![0]!;
      const [yy, mm, dd] = first.date.split('-').map(Number) as [number, number, number];
      expect(new Date(yy, mm - 1, dd).getDay()).toBe(0);
    }
  });

  it('handles December -> January edges', () => {
    const weeks = monthGrid(2025, 12);
    const flat = weeks.flat();
    expect(flat.filter((d) => d.inMonth)).toHaveLength(31);
    // Dec 1 2025 is a Monday, so cell 0 is Nov 30 (Sunday).
    expect(flat[0]!.date).toBe('2025-11-30');
    expect(flat[0]!.inMonth).toBe(false);
    // Grid ends in January 2026.
    expect(flat[flat.length - 1]!.date).toBe('2026-01-03');
  });
});
