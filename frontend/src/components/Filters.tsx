import { useEffect, useState } from 'react';
import type { CalendarFilters, Meta } from '../api/client';

interface FiltersProps {
  meta: Meta | undefined;
  filters: CalendarFilters;
  onChange: (filters: CalendarFilters) => void;
}

/** Debounce a value by `delay` ms. */
export function useDebouncedValue<T>(value: T, delay: number): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), delay);
    return () => window.clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}

export function Filters({ meta, filters, onChange }: FiltersProps) {
  const [symbolInput, setSymbolInput] = useState(filters.symbol ?? '');
  const debouncedSymbol = useDebouncedValue(symbolInput, 300);

  useEffect(() => {
    const next = debouncedSymbol.trim();
    if ((filters.symbol ?? '') !== next) {
      onChange({ ...filters, symbol: next || undefined });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debouncedSymbol]);

  return (
    <div className="flex flex-wrap items-center gap-2">
      <label className="flex items-center gap-1.5 text-xs text-term-muted">
        <span className="sr-only sm:not-sr-only">Account</span>
        <select
          aria-label="Account filter"
          className="field"
          value={filters.account_id ?? ''}
          onChange={(e) =>
            onChange({ ...filters, account_id: e.target.value || undefined })
          }
        >
          <option value="">All accounts</option>
          {(meta?.accounts ?? []).map((a) => (
            <option key={a.id} value={a.id}>
              {a.masked}
            </option>
          ))}
        </select>
      </label>

      <label className="flex items-center gap-1.5 text-xs text-term-muted">
        <span className="sr-only sm:not-sr-only">Asset</span>
        <select
          aria-label="Asset class filter"
          className="field"
          value={filters.asset_category ?? ''}
          onChange={(e) =>
            onChange({ ...filters, asset_category: e.target.value || undefined })
          }
        >
          <option value="">All assets</option>
          {(meta?.asset_categories ?? []).map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
      </label>

      <label className="flex items-center gap-1.5 text-xs text-term-muted">
        <span className="sr-only sm:not-sr-only">Venue</span>
        <select
          aria-label="Venue filter"
          className="field"
          value={filters.venue ?? ''}
          onChange={(e) => onChange({ ...filters, venue: e.target.value || undefined })}
        >
          <option value="">All venues</option>
          {(meta?.venues ?? []).map((v) => (
            <option key={v} value={v}>
              {v}
            </option>
          ))}
        </select>
      </label>

      <input
        type="search"
        aria-label="Symbol search"
        placeholder="Symbol…"
        className="field w-28"
        value={symbolInput}
        onChange={(e) => setSymbolInput(e.target.value)}
      />
    </div>
  );
}
