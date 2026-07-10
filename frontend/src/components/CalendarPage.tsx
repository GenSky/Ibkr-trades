import { useState } from 'react';
import type { CalendarFilters, Meta, Metric } from '../api/client';
import { summaryForMetric } from '../api/client';
import { useCalendar } from '../api/queries';
import { monthName } from '../lib/calendar';
import { CalendarGrid } from './CalendarGrid';
import { DayDrawer } from './DayDrawer';
import { Filters } from './Filters';
import { MetricToggle } from './MetricToggle';
import { SummaryCards } from './SummaryCards';

interface CalendarPageProps {
  meta: Meta | undefined;
}

export function CalendarPage({ meta }: CalendarPageProps) {
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1); // 1-based
  const [metric, setMetric] = useState<Metric>('realized');
  const [filters, setFilters] = useState<CalendarFilters>({});
  const [selectedDate, setSelectedDate] = useState<string | null>(null);

  const calendar = useCalendar(year, month, filters);
  const summary = summaryForMetric(calendar.data, metric);

  function prevMonth() {
    if (month === 1) {
      setMonth(12);
      setYear((y) => y - 1);
    } else {
      setMonth((m) => m - 1);
    }
  }

  function nextMonth() {
    if (month === 12) {
      setMonth(1);
      setYear((y) => y + 1);
    } else {
      setMonth((m) => m + 1);
    }
  }

  function goToday() {
    const d = new Date();
    setYear(d.getFullYear());
    setMonth(d.getMonth() + 1);
  }

  const years = meta?.years?.length ? meta.years : [year];
  const yearOptions = years.includes(year) ? years : [...years, year].sort((a, b) => a - b);

  return (
    <div className="space-y-3">
      <SummaryCards summary={summary} loading={calendar.isLoading} />

      <div className="panel flex flex-wrap items-center gap-x-4 gap-y-2 px-3 py-2">
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={prevMonth}
            aria-label="Previous month"
            className="rounded border border-term-border px-2 py-1 text-sm text-term-muted hover:text-term-text"
          >
            ‹
          </button>
          <button
            type="button"
            onClick={nextMonth}
            aria-label="Next month"
            className="rounded border border-term-border px-2 py-1 text-sm text-term-muted hover:text-term-text"
          >
            ›
          </button>
          <button
            type="button"
            onClick={goToday}
            className="ml-1 rounded border border-term-border px-2 py-1 text-xs text-term-muted hover:text-term-text"
          >
            Today
          </button>
        </div>

        <div className="flex items-center gap-2">
          <h2 className="min-w-[6.5rem] text-sm font-semibold text-term-text">
            {monthName(month)}
          </h2>
          <select
            aria-label="Year"
            className="field"
            value={year}
            onChange={(e) => setYear(Number(e.target.value))}
          >
            {yearOptions.map((y) => (
              <option key={y} value={y}>
                {y}
              </option>
            ))}
          </select>
        </div>

        <Filters meta={meta} filters={filters} onChange={setFilters} />

        <div className="ml-auto">
          <MetricToggle value={metric} onChange={setMetric} />
        </div>
      </div>

      {calendar.isError ? (
        <p role="alert" className="panel px-3 py-4 text-sm text-red-400">
          Failed to load calendar:{' '}
          {calendar.error instanceof Error ? calendar.error.message : 'unknown error'}
        </p>
      ) : (
        <div className="panel p-2">
          <CalendarGrid
            year={year}
            month={month}
            days={calendar.data?.days ?? []}
            metric={metric}
            onSelectDay={setSelectedDate}
          />
        </div>
      )}

      {selectedDate ? (
        <DayDrawer
          date={selectedDate}
          filters={filters}
          onClose={() => setSelectedDate(null)}
        />
      ) : null}
    </div>
  );
}
