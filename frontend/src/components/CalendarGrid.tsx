import { useMemo, useRef } from 'react';
import type { KeyboardEvent } from 'react';
import type { CalendarDay, Metric } from '../api/client';
import { dayValueForMetric } from '../api/client';
import { monthGrid, todayISO, WEEKDAY_LABELS } from '../lib/calendar';
import { parseAmount } from '../lib/money';
import { DayCell } from './DayCell';

interface CalendarGridProps {
  year: number;
  month: number;
  days: CalendarDay[];
  metric: Metric;
  onSelectDay: (date: string) => void;
}

export function CalendarGrid({ year, month, days, metric, onSelectDay }: CalendarGridProps) {
  const weeks = useMemo(() => monthGrid(year, month), [year, month]);
  const gridRef = useRef<HTMLDivElement>(null);
  const today = todayISO();

  const byDate = useMemo(() => {
    const map = new Map<string, CalendarDay>();
    for (const d of days) map.set(d.date, d);
    return map;
  }, [days]);

  const { maxWin, maxLossAbs } = useMemo(() => {
    let win = 0;
    let loss = 0;
    for (const d of days) {
      const v = parseAmount(dayValueForMetric(d, metric));
      if (v > win) win = v;
      if (v < loss) loss = v;
    }
    return { maxWin: win, maxLossAbs: Math.abs(loss) };
  }, [days, metric]);

  // Arrow-key navigation between focusable day buttons.
  function handleKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    const target = e.target as HTMLElement;
    const idxAttr = target.getAttribute('data-cell-index');
    if (idxAttr === null) return;
    const deltas: Record<string, number> = {
      ArrowRight: 1,
      ArrowLeft: -1,
      ArrowDown: 7,
      ArrowUp: -7,
    };
    const delta = deltas[e.key];
    if (delta === undefined) return;
    e.preventDefault();
    const total = weeks.length * 7;
    let next = Number(idxAttr) + delta;
    while (next >= 0 && next < total) {
      const el = gridRef.current?.querySelector<HTMLButtonElement>(
        `[data-cell-index="${next}"]:not(:disabled)`,
      );
      if (el) {
        el.focus();
        return;
      }
      next += delta;
    }
  }

  return (
    <div ref={gridRef} role="grid" aria-label="Trading calendar" onKeyDown={handleKeyDown}>
      <div role="row" className="grid grid-cols-7 gap-px pb-1">
        {WEEKDAY_LABELS.map((label) => (
          <div
            key={label}
            role="columnheader"
            className="px-1 text-center text-[10px] font-medium uppercase tracking-wider text-term-faint"
          >
            {label}
          </div>
        ))}
      </div>
      <div className="grid grid-cols-7 gap-1">
        {weeks.flat().map((cell, idx) => {
          const day = byDate.get(cell.date);
          return (
            <DayCell
              key={cell.date}
              cellIndex={idx}
              date={cell.date}
              dayNumber={cell.day}
              inMonth={cell.inMonth}
              isToday={cell.date === today}
              day={cell.inMonth ? day : undefined}
              metric={metric}
              maxWin={maxWin}
              maxLossAbs={maxLossAbs}
              onSelect={onSelectDay}
            />
          );
        })}
      </div>
    </div>
  );
}
