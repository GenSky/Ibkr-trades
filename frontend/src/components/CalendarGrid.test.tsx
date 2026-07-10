import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { CalendarGrid } from './CalendarGrid';
import type { CalendarDay } from '../api/client';

function day(overrides: Partial<CalendarDay> & { date: string }): CalendarDay {
  return {
    realized_pnl: '0.00',
    settlement_cash: '0.00',
    mtm_pnl: '0.00',
    executions: 0,
    positions: 0,
    fees: '0.00',
    adjustments: '0.00',
    unresolved: false,
    has_activity: false,
    ...overrides,
  };
}

const JULY_DAYS: CalendarDay[] = [
  day({
    date: '2026-07-08',
    realized_pnl: '125.50',
    executions: 6,
    positions: 2,
    fees: '3.25',
    has_activity: true,
  }),
  day({
    date: '2026-07-09',
    realized_pnl: '-50.00',
    executions: 2,
    positions: 1,
    has_activity: true,
    unresolved: true,
  }),
];

describe('CalendarGrid', () => {
  it('renders 35 cells for July 2026 (5 weeks)', () => {
    render(
      <CalendarGrid year={2026} month={7} days={JULY_DAYS} metric="realized" onSelectDay={() => {}} />,
    );
    expect(screen.getAllByTestId('day-cell')).toHaveLength(35);
  });

  it('renders 42 cells for August 2026 (6 weeks)', () => {
    render(
      <CalendarGrid year={2026} month={8} days={[]} metric="realized" onSelectDay={() => {}} />,
    );
    expect(screen.getAllByTestId('day-cell')).toHaveLength(42);
  });

  it('shows the day P&L for the selected metric', () => {
    render(
      <CalendarGrid year={2026} month={7} days={JULY_DAYS} metric="realized" onSelectDay={() => {}} />,
    );
    expect(screen.getByText('+$125.50')).toBeInTheDocument();
    expect(screen.getByText('-$50.00')).toBeInTheDocument();
  });

  it('fires onSelectDay when an active day is clicked', () => {
    const onSelect = vi.fn();
    render(
      <CalendarGrid year={2026} month={7} days={JULY_DAYS} metric="realized" onSelectDay={onSelect} />,
    );
    const button = screen.getByRole('button', { name: /2026-07-08/ });
    fireEvent.click(button);
    expect(onSelect).toHaveBeenCalledTimes(1);
    expect(onSelect).toHaveBeenCalledWith('2026-07-08');
  });

  it('does not fire onSelectDay for days without activity', () => {
    const onSelect = vi.fn();
    render(
      <CalendarGrid year={2026} month={7} days={JULY_DAYS} metric="realized" onSelectDay={onSelect} />,
    );
    const inactive = screen.getByRole('button', { name: /2026-07-01/ });
    expect(inactive).toBeDisabled();
    fireEvent.click(inactive);
    expect(onSelect).not.toHaveBeenCalled();
  });

  it('renders the unresolved badge on unresolved days', () => {
    render(
      <CalendarGrid year={2026} month={7} days={JULY_DAYS} metric="realized" onSelectDay={() => {}} />,
    );
    const badge = screen.getByText('!');
    expect(badge).toBeInTheDocument();
    expect(badge).toHaveAttribute('title', 'Unresolved — needs review');
    // The unresolved day button announces its state.
    expect(screen.getByRole('button', { name: /2026-07-09.*unresolved/ })).toBeInTheDocument();
  });
});
