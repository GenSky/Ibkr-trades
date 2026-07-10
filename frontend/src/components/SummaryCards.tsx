import type { MetricSummary } from '../api/client';
import { formatMoney, formatPercent, formatSigned, pnlClass } from '../lib/money';

interface SummaryCardsProps {
  summary: MetricSummary | undefined;
  loading?: boolean;
}

interface Card {
  label: string;
  value: string;
  className?: string;
  sub?: string;
}

export function SummaryCards({ summary, loading = false }: SummaryCardsProps) {
  const dash = loading ? '…' : '—';
  const cards: Card[] = summary
    ? [
        {
          label: 'Month P&L',
          value: formatSigned(summary.month_pnl),
          className: pnlClass(summary.month_pnl),
        },
        {
          label: 'YTD P&L',
          value: formatSigned(summary.ytd_pnl),
          className: pnlClass(summary.ytd_pnl),
        },
        { label: 'Active days', value: String(summary.active_days) },
        {
          label: 'Winning days',
          value: String(summary.winning_days),
          className: 'text-green-400',
        },
        {
          label: 'Losing days',
          value: String(summary.losing_days),
          className: 'text-red-400',
        },
        { label: 'Win rate', value: formatPercent(summary.win_rate) },
        {
          label: 'Avg win',
          value: formatSigned(summary.avg_win),
          className: pnlClass(summary.avg_win),
        },
        {
          label: 'Avg loss',
          value: formatSigned(summary.avg_loss),
          className: pnlClass(summary.avg_loss),
        },
        { label: 'Profit factor', value: summary.profit_factor || '—' },
        { label: 'Total fees', value: formatMoney(summary.total_fees) },
        {
          label: 'Best day',
          value: summary.best_day ? formatSigned(summary.best_day.pnl) : '—',
          className: summary.best_day ? pnlClass(summary.best_day.pnl) : undefined,
          sub: summary.best_day?.date,
        },
        {
          label: 'Worst day',
          value: summary.worst_day ? formatSigned(summary.worst_day.pnl) : '—',
          className: summary.worst_day ? pnlClass(summary.worst_day.pnl) : undefined,
          sub: summary.worst_day?.date,
        },
      ]
    : Array.from({ length: 12 }, (_, i) => ({
        label: [
          'Month P&L',
          'YTD P&L',
          'Active days',
          'Winning days',
          'Losing days',
          'Win rate',
          'Avg win',
          'Avg loss',
          'Profit factor',
          'Total fees',
          'Best day',
          'Worst day',
        ][i] as string,
        value: dash,
      }));

  return (
    <section aria-label="Monthly summary" className="grid grid-cols-2 gap-2 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-6">
      {cards.map((card) => (
        <div key={card.label} className="panel px-3 py-2">
          <div className="text-[10px] font-medium uppercase tracking-wider text-term-faint">
            {card.label}
          </div>
          <div className={`num mt-0.5 truncate text-sm font-semibold ${card.className ?? 'text-term-text'}`}>
            {card.value}
          </div>
          {card.sub ? <div className="num text-[10px] text-term-faint">{card.sub}</div> : null}
        </div>
      ))}
    </section>
  );
}
