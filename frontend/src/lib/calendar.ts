/**
 * Pure calendar-grid math. Sunday-first (US convention).
 * `month` is 1-based (1 = January) to match the API.
 */

export interface GridDay {
  /** YYYY-MM-DD */
  date: string;
  /** Day of month, 1-31 */
  day: number;
  /** Whether the cell belongs to the requested month */
  inMonth: boolean;
}

export function toISODate(d: Date): string {
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${d.getFullYear()}-${m}-${day}`;
}

export function daysInMonth(year: number, month: number): number {
  return new Date(year, month, 0).getDate();
}

/**
 * Build the visible weeks for a month: an array of weeks, each week an
 * array of 7 GridDays starting on Sunday. Leading/trailing cells from
 * neighboring months are included with inMonth=false. The grid contains
 * exactly enough whole weeks to cover the month (4, 5, or 6 rows).
 */
export function monthGrid(year: number, month: number): GridDay[][] {
  const first = new Date(year, month - 1, 1);
  const startOffset = first.getDay(); // 0 = Sunday
  const totalDays = daysInMonth(year, month);
  const cellCount = Math.ceil((startOffset + totalDays) / 7) * 7;

  const weeks: GridDay[][] = [];
  for (let i = 0; i < cellCount; i += 7) {
    const week: GridDay[] = [];
    for (let j = 0; j < 7; j += 1) {
      const d = new Date(year, month - 1, 1 - startOffset + i + j);
      week.push({
        date: toISODate(d),
        day: d.getDate(),
        inMonth: d.getMonth() === month - 1 && d.getFullYear() === year,
      });
    }
    weeks.push(week);
  }
  return weeks;
}

export const WEEKDAY_LABELS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'] as const;

export const MONTH_NAMES = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
] as const;

export function monthName(month: number): string {
  return MONTH_NAMES[month - 1] ?? '';
}

/** Today's date in the browser's local zone as YYYY-MM-DD. */
export function todayISO(): string {
  return toISODate(new Date());
}
