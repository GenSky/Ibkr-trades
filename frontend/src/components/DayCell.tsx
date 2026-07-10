import type { CalendarDay, Metric } from '../api/client';
import { dayValueForMetric } from '../api/client';
import { compactMoney, formatMoney, parseAmount, pnlBgClass, pnlClass } from '../lib/money';

interface DayCellProps {
  date: string;
  dayNumber: number;
  inMonth: boolean;
  isToday: boolean;
  day: CalendarDay | undefined;
  metric: Metric;
  maxWin: number;
  maxLossAbs: number;
  cellIndex: number;
  onSelect: (date: string) => void;
}

export function DayCell({
  date,
  dayNumber,
  inMonth,
  isToday,
  day,
  metric,
  maxWin,
  maxLossAbs,
  cellIndex,
  onSelect,
}: DayCellProps) {
  if (!inMonth) {
    return (
      <div
        data-testid="day-cell"
        aria-hidden="true"
        className="min-h-[3.25rem] rounded-sm border border-transparent bg-term-bg/60 p-1 sm:min-h-[5.5rem]"
      />
    );
  }

  const value = day ? parseAmount(dayValueForMetric(day, metric)) : 0;
  const hasActivity = Boolean(day?.has_activity);
  const unresolved = Boolean(day?.unresolved);
  const bg = day && hasActivity ? pnlBgClass(value, maxWin, maxLossAbs) : '';
  const pnlText = day ? compactMoney(dayValueForMetric(day, metric)) : '';

  const ariaLabel = day
    ? `${date}: P&L ${pnlText}, ${day.executions} executions, ${day.positions} positions${
        unresolved ? ', unresolved' : ''
      }`
    : `${date}: no activity`;

  return (
    <button
      type="button"
      data-testid="day-cell"
      data-cell-index={cellIndex}
      data-date={date}
      disabled={!hasActivity}
      onClick={() => hasActivity && onSelect(date)}
      aria-label={ariaLabel}
      className={`relative flex min-h-[3.25rem] flex-col items-stretch rounded-sm border p-1 text-left transition-colors sm:min-h-[5.5rem] sm:p-1.5 ${
        unresolved
          ? 'border-dashed border-amber-500/70'
          : 'border-term-border'
      } ${bg || 'bg-term-panel'} ${
        hasActivity ? 'cursor-pointer hover:border-sky-500/60' : 'cursor-default opacity-90'
      } ${isToday ? 'ring-1 ring-inset ring-sky-500/60' : ''}`}
    >
      <div className="flex items-start justify-between">
        <span
          className={`num text-[10px] leading-none sm:text-xs ${
            isToday ? 'font-bold text-sky-300' : 'text-term-muted'
          }`}
        >
          {dayNumber}
        </span>
        {unresolved ? (
          <span
            aria-label="Unresolved"
            title="Unresolved — needs review"
            className="num inline-flex h-3.5 w-3.5 items-center justify-center rounded-full bg-amber-500/25 text-[9px] font-bold leading-none text-amber-400"
          >
            !
          </span>
        ) : null}
      </div>

      {day && hasActivity ? (
        <>
          <div className={`num mt-auto text-[10px] font-semibold sm:text-sm ${pnlClass(value)}`}>
            {pnlText}
          </div>
          <div className="num hidden text-[10px] leading-tight text-term-faint sm:block">
            {day.executions} exec · {day.positions} pos
          </div>
          <div className="num hidden text-[10px] leading-tight text-term-faint sm:block">
            fees {formatMoney(day.fees)}
          </div>
        </>
      ) : null}
    </button>
  );
}
