import { useEffect, useRef, useState } from 'react';
import type { FormEvent, KeyboardEvent, ReactNode } from 'react';
import type {
  Adjustment,
  BreakdownRow,
  CalendarFilters,
  EventGroup,
  Execution,
  LotMatch,
  OpenLot,
  ReconciliationCheck,
  ReconciliationStatus,
  Settlement,
} from '../api/client';
import { useCreateAdjustment, useDay } from '../api/queries';
import { formatMoney, formatSigned, pnlClass } from '../lib/money';

// ---------- helpers ----------

/** "2026-07-08T06:31:00-07:00" -> "06:31:00" (already Pacific per contract). */
function pacificTime(iso: string): string {
  const t = iso.split('T')[1];
  return t ? t.slice(0, 8) : iso;
}

const RECON_LABELS: Record<ReconciliationStatus, { label: string; className: string }> = {
  reconciled: {
    label: 'Reconciled',
    className: 'bg-green-500/15 text-green-400 border-green-500/40',
  },
  reconciled_timing: {
    label: 'Timing difference',
    className: 'bg-sky-500/15 text-sky-400 border-sky-500/40',
  },
  unresolved: {
    label: 'Unresolved',
    className: 'bg-amber-500/15 text-amber-400 border-amber-500/40',
  },
  missing_source: {
    label: 'Missing source data',
    className: 'bg-zinc-500/15 text-zinc-400 border-zinc-500/40',
  },
};

function ReconPill({ status }: { status: ReconciliationStatus }) {
  const cfg = RECON_LABELS[status] ?? RECON_LABELS.missing_source;
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${cfg.className}`}
    >
      {cfg.label}
    </span>
  );
}

function Section({
  title,
  defaultOpen = true,
  badge,
  children,
}: {
  title: string;
  defaultOpen?: boolean;
  badge?: ReactNode;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <section className="border-b border-term-border">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center justify-between gap-2 px-4 py-2.5 text-left text-xs font-semibold uppercase tracking-wider text-term-muted hover:text-term-text"
      >
        <span className="flex items-center gap-2">
          {title}
          {badge}
        </span>
        <span aria-hidden="true" className="text-term-faint">
          {open ? '▾' : '▸'}
        </span>
      </button>
      {open ? <div className="px-4 pb-4">{children}</div> : null}
    </section>
  );
}

function Table({ headers, children }: { headers: string[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto rounded border border-term-border">
      <table className="w-full min-w-max border-collapse text-left">
        <thead className="bg-term-raised">
          <tr>
            {headers.map((h) => (
              <th key={h} scope="col" className="th">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-term-border">{children}</tbody>
      </table>
    </div>
  );
}

function Money({ value, signed = false }: { value: string; signed?: boolean }) {
  return (
    <span className={`num ${pnlClass(value)}`}>
      {signed ? formatSigned(value) : formatMoney(value)}
    </span>
  );
}

function CalcLines({ lines }: { lines: string[] }) {
  return (
    <pre className="num overflow-x-auto rounded bg-term-bg px-3 py-2 text-[11px] leading-relaxed text-term-muted">
      {lines.join('\n')}
    </pre>
  );
}

// ---------- sub-tables ----------

function BreakdownTable({ rows, keyLabel }: { rows: BreakdownRow[]; keyLabel: string }) {
  if (rows.length === 0) return <p className="text-xs text-term-faint">None.</p>;
  return (
    <Table headers={[keyLabel, 'Realized P&L', 'Fees', 'Execs']}>
      {rows.map((row) => (
        <tr key={row.key}>
          <td className="td">
            <span className="font-medium text-term-text">{row.key}</span>
            {row.description ? (
              <span className="ml-1.5 text-term-faint">{row.description}</span>
            ) : null}
          </td>
          <td className="td">
            <Money value={row.realized_pnl} signed />
          </td>
          <td className="td">
            <Money value={row.fees} />
          </td>
          <td className="td num text-term-muted">{row.executions}</td>
        </tr>
      ))}
    </Table>
  );
}

function ExecutionsTable({ executions }: { executions: Execution[] }) {
  if (executions.length === 0) return <p className="text-xs text-term-faint">No executions.</p>;
  return (
    <Table
      headers={[
        'Time (PT)',
        'Account',
        'Symbol',
        'Side',
        'O/C',
        'Qty',
        'Price',
        'Proceeds',
        'Comm',
        'Fees',
        'Net cash',
      ]}
    >
      {executions.map((ex) => (
        <tr key={ex.id} className={ex.unresolved ? 'bg-amber-500/10' : undefined}>
          <td className="td num text-term-muted">{pacificTime(ex.time_pacific)}</td>
          <td className="td num text-term-muted">{ex.account}</td>
          <td className="td">
            <span className="font-medium text-term-text">{ex.symbol}</span>
            {ex.event_group_id !== null ? (
              <span
                title="Part of an event contract group"
                className="ml-1.5 rounded bg-violet-500/20 px-1 py-px text-[9px] font-semibold uppercase text-violet-300"
              >
                grp
              </span>
            ) : null}
            {ex.unresolved ? (
              <span className="ml-1.5 rounded bg-amber-500/20 px-1 py-px text-[9px] font-semibold uppercase text-amber-400">
                unresolved
              </span>
            ) : null}
          </td>
          <td
            className={`td font-medium ${ex.side === 'BUY' ? 'text-sky-400' : 'text-orange-400'}`}
          >
            {ex.side}
          </td>
          <td className="td text-term-muted">{ex.open_close}</td>
          <td className="td num">{ex.quantity}</td>
          <td className="td num">{formatMoney(ex.price)}</td>
          <td className="td">
            <Money value={ex.proceeds} />
          </td>
          <td className="td">
            <Money value={ex.commission} />
          </td>
          <td className="td">
            <Money value={ex.fees} />
          </td>
          <td className="td">
            <Money value={ex.net_cash} />
          </td>
        </tr>
      ))}
    </Table>
  );
}

function LotMatchesTable({ lots }: { lots: LotMatch[] }) {
  const [expanded, setExpanded] = useState<Set<number>>(new Set());
  if (lots.length === 0) return <p className="text-xs text-term-faint">No lot matches.</p>;

  function toggle(id: number) {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  const COLS = 12;
  return (
    <Table
      headers={[
        'Symbol',
        'Qty',
        'Open',
        'Close',
        'Open cost',
        'Close proceeds',
        'Open comm',
        'Close comm',
        'Other fees',
        'Realized P&L',
        'Kind',
        '',
      ]}
    >
      {lots.map((lot) => (
        <FragmentRow key={lot.id}>
          <tr>
            <td className="td font-medium text-term-text">{lot.symbol}</td>
            <td className="td num">{lot.quantity}</td>
            <td className="td num text-term-muted">
              {lot.open_date} @ {formatMoney(lot.open_price)}
            </td>
            <td className="td num text-term-muted">
              {lot.close_date} @ {formatMoney(lot.close_price)}
            </td>
            <td className="td">
              <Money value={lot.open_cost} />
            </td>
            <td className="td">
              <Money value={lot.close_proceeds} />
            </td>
            <td className="td">
              <Money value={lot.open_commission_alloc} />
            </td>
            <td className="td">
              <Money value={lot.close_commission} />
            </td>
            <td className="td">
              <Money value={lot.other_fees} />
            </td>
            <td className="td font-semibold">
              <Money value={lot.realized_pnl} signed />
            </td>
            <td className="td text-term-muted">{lot.kind}</td>
            <td className="td">
              <button
                type="button"
                aria-expanded={expanded.has(lot.id)}
                onClick={() => toggle(lot.id)}
                className="whitespace-nowrap rounded border border-term-border px-1.5 py-0.5 text-[10px] text-term-muted hover:text-term-text"
              >
                {expanded.has(lot.id) ? 'Hide calculation' : 'Show calculation'}
              </button>
            </td>
          </tr>
          {expanded.has(lot.id) ? (
            <tr>
              <td colSpan={COLS} className="px-2 py-2">
                <CalcLines lines={lot.calculation} />
              </td>
            </tr>
          ) : null}
        </FragmentRow>
      ))}
    </Table>
  );
}

// React fragments cannot take key inside table bodies cleanly via <></>; tiny helper.
function FragmentRow({ children }: { children: ReactNode }) {
  return <>{children}</>;
}

function OpenLotsTable({ lots }: { lots: OpenLot[] }) {
  if (lots.length === 0) return <p className="text-xs text-term-faint">No open lots.</p>;
  return (
    <Table headers={['Symbol', 'Opened', 'Qty open', 'Price', 'Cost open']}>
      {lots.map((lot, i) => (
        <tr key={`${lot.symbol}-${lot.opened}-${i}`}>
          <td className="td font-medium text-term-text">{lot.symbol}</td>
          <td className="td num text-term-muted">{lot.opened}</td>
          <td className="td num">{lot.quantity_open}</td>
          <td className="td num">{formatMoney(lot.price)}</td>
          <td className="td">
            <Money value={lot.cost_open} />
          </td>
        </tr>
      ))}
    </Table>
  );
}

function SettlementsList({ settlements }: { settlements: Settlement[] }) {
  if (settlements.length === 0) return <p className="text-xs text-term-faint">No settlements.</p>;
  return (
    <ul className="space-y-1.5">
      {settlements.map((s) => (
        <li
          key={s.id}
          className="flex flex-wrap items-baseline justify-between gap-2 rounded border border-term-border bg-term-raised px-3 py-2 text-xs"
        >
          <div>
            <span className="font-medium text-term-text">{s.symbol}</span>
            <span className="ml-2 text-term-faint">{s.description}</span>
            <span className="ml-2 rounded bg-zinc-500/20 px-1 py-px text-[9px] uppercase text-zinc-400">
              {s.kind}
            </span>
            <span className="ml-1 text-[10px] text-term-faint">({s.source_section})</span>
          </div>
          <Money value={s.amount} signed />
        </li>
      ))}
    </ul>
  );
}

function EventGroups({ groups }: { groups: EventGroup[] }) {
  const [expanded, setExpanded] = useState<Set<number>>(new Set());
  if (groups.length === 0) {
    return <p className="text-xs text-term-faint">No event contract groups.</p>;
  }

  function toggle(id: number) {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  return (
    <div className="space-y-3">
      {groups.map((group) => {
        const unresolved = group.status === 'unresolved';
        return (
          <div
            key={group.id}
            className={`rounded border p-3 ${
              unresolved
                ? 'border-dashed border-amber-500/70 bg-amber-500/5'
                : 'border-term-border bg-term-raised'
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-sm font-semibold text-term-text">
                {group.market}
                <span className="ml-2 text-xs font-normal text-term-faint">{group.venue}</span>
              </div>
              <span
                className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
                  unresolved
                    ? 'border-amber-500/40 bg-amber-500/15 text-amber-400'
                    : 'border-green-500/40 bg-green-500/15 text-green-400'
                }`}
              >
                {group.status}
              </span>
            </div>
            {unresolved ? (
              <p className="mt-1 text-xs font-medium text-amber-400">
                Unresolved — needs review
              </p>
            ) : null}

            <div className="mt-2">
              <ExecutionsTable executions={group.legs} />
            </div>

            <dl className="num mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-xs sm:grid-cols-3">
              <div className="flex justify-between gap-2">
                <dt className="text-term-faint">Original cost</dt>
                <dd>
                  <Money value={group.opening_cost} />
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-term-faint">Closing cash</dt>
                <dd>
                  <Money value={group.closing_cash} />
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-term-faint">Settlement</dt>
                <dd>
                  <Money value={group.settlement_amount} />
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-term-faint">Fees</dt>
                <dd>
                  <Money value={group.fees} />
                </dd>
              </div>
              <div className="flex justify-between gap-2 font-semibold">
                <dt className="text-term-faint">Final net P&L</dt>
                <dd>
                  <Money value={group.net_pnl} signed />
                </dd>
              </div>
            </dl>

            <button
              type="button"
              aria-expanded={expanded.has(group.id)}
              onClick={() => toggle(group.id)}
              className="mt-2 rounded border border-term-border px-1.5 py-0.5 text-[10px] text-term-muted hover:text-term-text"
            >
              {expanded.has(group.id) ? 'Hide calculation' : 'Show calculation'}
            </button>
            {expanded.has(group.id) ? (
              <div className="mt-2">
                <CalcLines lines={group.calculation} />
              </div>
            ) : null}
          </div>
        );
      })}
    </div>
  );
}

function AdjustmentsSection({ date, adjustments }: { date: string; adjustments: Adjustment[] }) {
  const mutation = useCreateAdjustment();
  const [form, setForm] = useState({
    date,
    amount: '',
    category: 'correction',
    explanation: '',
  });

  useEffect(() => {
    setForm((f) => ({ ...f, date }));
  }, [date]);

  function submit(e: FormEvent) {
    e.preventDefault();
    mutation.mutate(form, {
      onSuccess: () => setForm({ date, amount: '', category: 'correction', explanation: '' }),
    });
  }

  return (
    <div className="space-y-3">
      {adjustments.length === 0 ? (
        <p className="text-xs text-term-faint">No manual adjustments for this day.</p>
      ) : (
        <ul className="space-y-1.5">
          {adjustments.map((adj) => (
            <li
              key={adj.id}
              className="flex flex-wrap items-baseline justify-between gap-2 rounded border border-term-border bg-term-raised px-3 py-2 text-xs"
            >
              <div>
                <span className="rounded bg-zinc-500/20 px-1 py-px text-[9px] uppercase text-zinc-400">
                  {adj.category}
                </span>
                <span className="ml-2 text-term-text">{adj.explanation}</span>
              </div>
              <Money value={adj.amount} signed />
            </li>
          ))}
        </ul>
      )}

      <form onSubmit={submit} className="space-y-2 rounded border border-term-border bg-term-raised p-3">
        <div className="text-xs font-semibold uppercase tracking-wider text-term-muted">
          Add adjustment
        </div>
        <div className="flex flex-wrap gap-2">
          <label className="text-xs text-term-muted">
            Date
            <input
              type="date"
              required
              className="field mt-0.5 block"
              value={form.date}
              onChange={(e) => setForm({ ...form, date: e.target.value })}
            />
          </label>
          <label className="text-xs text-term-muted">
            Amount
            <input
              type="text"
              required
              inputMode="decimal"
              pattern="-?\d+(\.\d+)?"
              placeholder="-5.00"
              className="field num mt-0.5 block w-24"
              value={form.amount}
              onChange={(e) => setForm({ ...form, amount: e.target.value })}
            />
          </label>
          <label className="text-xs text-term-muted">
            Category
            <select
              required
              className="field mt-0.5 block"
              value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value })}
            >
              <option value="correction">correction</option>
              <option value="fee">fee</option>
              <option value="dividend">dividend</option>
              <option value="transfer">transfer</option>
              <option value="other">other</option>
            </select>
          </label>
        </div>
        <label className="block text-xs text-term-muted">
          Explanation
          <textarea
            required
            rows={2}
            className="field mt-0.5 block w-full"
            value={form.explanation}
            onChange={(e) => setForm({ ...form, explanation: e.target.value })}
          />
        </label>
        <div className="flex items-center gap-2">
          <button
            type="submit"
            disabled={mutation.isPending}
            className="rounded bg-sky-600/80 px-3 py-1 text-xs font-semibold text-white hover:bg-sky-600 disabled:opacity-50"
          >
            {mutation.isPending ? 'Saving…' : 'Add adjustment'}
          </button>
          {mutation.isError ? (
            <span role="alert" className="text-xs text-red-400">
              {mutation.error instanceof Error ? mutation.error.message : 'Failed to save'}
            </span>
          ) : null}
        </div>
      </form>
    </div>
  );
}

function ReconChecksTable({ checks }: { checks: ReconciliationCheck[] }) {
  if (checks.length === 0) return <p className="text-xs text-term-faint">No checks.</p>;
  return (
    <Table headers={['Field', 'Ours', 'Reported', 'Difference', 'Status', 'Note']}>
      {checks.map((check, i) => (
        <tr key={`${check.field}-${i}`}>
          <td className="td text-term-text">{check.field}</td>
          <td className="td num">{check.ours}</td>
          <td className="td num">{check.reported}</td>
          <td className={`td num ${pnlClass(check.difference)}`}>{check.difference}</td>
          <td className="td text-term-muted">{check.status}</td>
          <td className="td text-term-faint">{check.note ?? ''}</td>
        </tr>
      ))}
    </Table>
  );
}

// ---------- drawer ----------

interface DayDrawerProps {
  date: string;
  filters: CalendarFilters;
  onClose: () => void;
}

export function DayDrawer({ date, filters, onClose }: DayDrawerProps) {
  const { data, isLoading, isError, error } = useDay(date, filters);
  const panelRef = useRef<HTMLDivElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    closeRef.current?.focus();
    return () => previous?.focus();
  }, []);

  useEffect(() => {
    function onKey(e: globalThis.KeyboardEvent) {
      if (e.key === 'Escape') onClose();
    }
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  // Basic focus trap: keep Tab within the panel.
  function trapTab(e: KeyboardEvent<HTMLDivElement>) {
    if (e.key !== 'Tab' || !panelRef.current) return;
    const focusables = panelRef.current.querySelectorAll<HTMLElement>(
      'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
    );
    if (focusables.length === 0) return;
    const first = focusables[0]!;
    const last = focusables[focusables.length - 1]!;
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  }

  const summary = data?.summary;

  return (
    <div className="fixed inset-0 z-40">
      <div
        aria-hidden="true"
        className="absolute inset-0 bg-black/60"
        onClick={onClose}
      />
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-label={`Day detail for ${date}`}
        onKeyDown={trapTab}
        className="absolute inset-y-0 right-0 flex w-full max-w-3xl flex-col overflow-hidden border-l border-term-border bg-term-panel shadow-2xl"
      >
        <header className="flex items-center justify-between gap-3 border-b border-term-border px-4 py-3">
          <div className="flex items-center gap-3">
            <h2 className="num text-sm font-bold text-term-text">{date}</h2>
            {data ? <ReconPill status={data.reconciliation.status} /> : null}
          </div>
          <button
            ref={closeRef}
            type="button"
            onClick={onClose}
            aria-label="Close day detail"
            className="rounded border border-term-border px-2 py-1 text-xs text-term-muted hover:text-term-text"
          >
            ✕ Close
          </button>
        </header>

        <div className="flex-1 overflow-y-auto">
          {isLoading ? (
            <p className="px-4 py-6 text-sm text-term-muted">Loading day detail…</p>
          ) : null}
          {isError ? (
            <p role="alert" className="px-4 py-6 text-sm text-red-400">
              Failed to load day: {error instanceof Error ? error.message : 'unknown error'}
            </p>
          ) : null}

          {data && summary ? (
            <>
              <Section title="Daily summary">
                <dl className="num grid grid-cols-2 gap-x-6 gap-y-1.5 text-xs sm:grid-cols-3">
                  {(
                    [
                      ['Realized', summary.realized_pnl, true],
                      ['Settlement', summary.settlement_cash, true],
                      ['MTM', summary.mtm_pnl, true],
                      ['Gross', summary.gross_pnl, true],
                      ['Commissions', summary.commissions, false],
                      ['Other fees', summary.other_fees, false],
                      ['Net', summary.net_pnl, true],
                      ['Adjustments', summary.adjustments, true],
                      ['Adjusted net', summary.adjusted_net, true],
                    ] as const
                  ).map(([label, value, signed]) => (
                    <div key={label} className="flex justify-between gap-2 border-b border-term-border/50 pb-1">
                      <dt className="text-term-faint">{label}</dt>
                      <dd>
                        <Money value={value} signed={signed} />
                      </dd>
                    </div>
                  ))}
                  <div className="flex justify-between gap-2 border-b border-term-border/50 pb-1">
                    <dt className="text-term-faint">Executions</dt>
                    <dd className="text-term-text">{summary.executions}</dd>
                  </div>
                  <div className="flex justify-between gap-2 border-b border-term-border/50 pb-1">
                    <dt className="text-term-faint">Positions</dt>
                    <dd className="text-term-text">{summary.positions}</dd>
                  </div>
                </dl>
              </Section>

              <Section title="Breakdown">
                <div className="space-y-3">
                  <div>
                    <h3 className="mb-1 text-[11px] font-medium uppercase text-term-faint">
                      By asset class
                    </h3>
                    <BreakdownTable rows={data.by_asset_category} keyLabel="Asset class" />
                  </div>
                  <div>
                    <h3 className="mb-1 text-[11px] font-medium uppercase text-term-faint">
                      By venue
                    </h3>
                    <BreakdownTable rows={data.by_venue} keyLabel="Venue" />
                  </div>
                  <div>
                    <h3 className="mb-1 text-[11px] font-medium uppercase text-term-faint">
                      By symbol
                    </h3>
                    <BreakdownTable rows={data.by_symbol} keyLabel="Symbol" />
                  </div>
                </div>
              </Section>

              <Section title={`Executions (${data.executions.length})`}>
                <ExecutionsTable executions={data.executions} />
              </Section>

              <Section title={`Lot matches — FIFO (${data.lot_matches.length})`}>
                <LotMatchesTable lots={data.lot_matches} />
              </Section>

              <Section title={`Open lots (${data.open_lots.length})`} defaultOpen={false}>
                <OpenLotsTable lots={data.open_lots} />
              </Section>

              <Section title={`Settlements (${data.settlements.length})`} defaultOpen={false}>
                <SettlementsList settlements={data.settlements} />
              </Section>

              <Section
                title={`Forecast / Event contracts (${data.event_groups.length})`}
                badge={
                  data.event_groups.some((g) => g.status === 'unresolved') ? (
                    <span className="rounded bg-amber-500/20 px-1.5 py-px text-[9px] font-bold text-amber-400">
                      needs review
                    </span>
                  ) : null
                }
              >
                <EventGroups groups={data.event_groups} />
              </Section>

              <Section title={`Manual adjustments (${data.adjustments.length})`}>
                <AdjustmentsSection date={date} adjustments={data.adjustments} />
              </Section>

              <Section title="Reconciliation checks" defaultOpen={false}>
                <ReconChecksTable checks={data.reconciliation.checks} />
              </Section>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
