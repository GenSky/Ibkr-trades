import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { SummaryCards } from './SummaryCards';
import type { MetricSummary } from '../api/client';

const SUMMARY: MetricSummary = {
  month_pnl: '1250.00',
  ytd_pnl: '5300.00',
  active_days: 12,
  winning_days: 8,
  losing_days: 4,
  win_rate: '66.7',
  avg_win: '220.10',
  avg_loss: '-110.00',
  profit_factor: '2.35',
  total_fees: '45.10',
  best_day: { date: '2026-07-08', pnl: '500.00' },
  worst_day: { date: '2026-07-02', pnl: '-210.00' },
};

describe('SummaryCards', () => {
  it('renders all twelve cards with values from props', () => {
    render(<SummaryCards summary={SUMMARY} />);

    expect(screen.getByText('Month P&L')).toBeInTheDocument();
    expect(screen.getByText('+$1,250.00')).toBeInTheDocument();

    expect(screen.getByText('YTD P&L')).toBeInTheDocument();
    expect(screen.getByText('+$5,300.00')).toBeInTheDocument();

    expect(screen.getByText('Active days')).toBeInTheDocument();
    expect(screen.getByText('12')).toBeInTheDocument();
    expect(screen.getByText('8')).toBeInTheDocument();
    expect(screen.getByText('4')).toBeInTheDocument();

    expect(screen.getByText('Win rate')).toBeInTheDocument();
    expect(screen.getByText('66.7%')).toBeInTheDocument();

    expect(screen.getByText('+$220.10')).toBeInTheDocument();
    expect(screen.getByText('-$110.00')).toBeInTheDocument();
    expect(screen.getByText('2.35')).toBeInTheDocument();
    expect(screen.getByText('$45.10')).toBeInTheDocument();

    expect(screen.getByText('+$500.00')).toBeInTheDocument();
    expect(screen.getByText('2026-07-08')).toBeInTheDocument();
    expect(screen.getByText('-$210.00')).toBeInTheDocument();
    expect(screen.getByText('2026-07-02')).toBeInTheDocument();
  });

  it('renders placeholders when no summary is available', () => {
    render(<SummaryCards summary={undefined} />);
    expect(screen.getByText('Month P&L')).toBeInTheDocument();
    expect(screen.getAllByText('—')).toHaveLength(12);
  });
});
