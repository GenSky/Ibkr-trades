import type { Metric } from '../api/client';

const OPTIONS: { value: Metric; label: string }[] = [
  { value: 'realized', label: 'Realized' },
  { value: 'mtm', label: 'MTM' },
  { value: 'settlement', label: 'Settlement' },
];

interface MetricToggleProps {
  value: Metric;
  onChange: (metric: Metric) => void;
}

export function MetricToggle({ value, onChange }: MetricToggleProps) {
  return (
    <div
      role="group"
      aria-label="P&L metric"
      className="inline-flex overflow-hidden rounded-md border border-term-border"
    >
      {OPTIONS.map((opt) => (
        <button
          key={opt.value}
          type="button"
          aria-pressed={value === opt.value}
          onClick={() => onChange(opt.value)}
          className={`px-3 py-1.5 text-xs font-medium transition-colors ${
            value === opt.value
              ? 'bg-sky-600/30 text-sky-300'
              : 'bg-term-panel text-term-muted hover:text-term-text'
          }`}
        >
          {opt.label}
        </button>
      ))}
    </div>
  );
}
