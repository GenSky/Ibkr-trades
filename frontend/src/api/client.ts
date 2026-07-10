/**
 * Typed fetch helpers + TypeScript interfaces mirroring docs/API_CONTRACT.md.
 * All monetary amounts are decimal STRINGS — never floats.
 */

// ---------- Contract types ----------

export interface HealthResponse {
  status: string;
  app: string;
}

export interface AccountRef {
  id: number;
  masked: string;
}

export interface Meta {
  accounts: AccountRef[];
  asset_categories: string[];
  venues: string[];
  years: number[];
  demo_mode: boolean;
}

export interface CalendarFilters {
  account_id?: number | string;
  asset_category?: string;
  venue?: string;
  symbol?: string;
}

export interface CalendarDay {
  date: string;
  realized_pnl: string;
  settlement_cash: string;
  mtm_pnl: string;
  executions: number;
  positions: number;
  fees: string;
  adjustments: string;
  unresolved: boolean;
  has_activity: boolean;
}

export interface DayExtreme {
  date: string;
  pnl: string;
}

export interface MetricSummary {
  month_pnl: string;
  ytd_pnl: string;
  active_days: number;
  winning_days: number;
  losing_days: number;
  win_rate: string;
  avg_win: string;
  avg_loss: string;
  profit_factor: string;
  total_fees: string;
  best_day: DayExtreme | null;
  worst_day: DayExtreme | null;
}

export interface CalendarResponse {
  year: number;
  month: number;
  days: CalendarDay[];
  summary?: MetricSummary;
  summary_realized?: MetricSummary;
  summary_settlement?: MetricSummary;
  summary_mtm?: MetricSummary;
}

export type Metric = 'realized' | 'mtm' | 'settlement';

export interface DaySummary {
  realized_pnl: string;
  settlement_cash: string;
  mtm_pnl: string;
  gross_pnl: string;
  commissions: string;
  other_fees: string;
  net_pnl: string;
  adjustments: string;
  adjusted_net: string;
  executions: number;
  positions: number;
}

export interface BreakdownRow {
  key: string;
  description?: string;
  realized_pnl: string;
  fees: string;
  executions: number;
}

export interface Execution {
  id: number;
  time_pacific: string;
  account: string;
  symbol: string;
  description: string;
  asset_category: string;
  venue: string;
  side: string;
  open_close: string;
  quantity: string;
  price: string;
  proceeds: string;
  commission: string;
  fees: string;
  net_cash: string;
  multiplier: string;
  order_id: string;
  exec_id: string;
  ibkr_realized_pnl: string;
  event_group_id: number | null;
  unresolved: boolean;
}

export type LotMatchKind =
  | 'trade'
  | 'expiration'
  | 'assignment'
  | 'exercise'
  | 'settlement';

export interface LotMatch {
  id: number;
  symbol: string;
  quantity: string;
  open_date: string;
  open_price: string;
  close_date: string;
  close_price: string;
  open_cost: string;
  close_proceeds: string;
  open_commission_alloc: string;
  close_commission: string;
  other_fees: string;
  realized_pnl: string;
  match_method: string;
  kind: LotMatchKind;
  calculation: string[];
}

export interface OpenLot {
  symbol: string;
  opened: string;
  quantity_open: string;
  price: string;
  cost_open: string;
}

export interface Settlement {
  id: number;
  symbol: string;
  description: string;
  amount: string;
  kind: string;
  source_section: string;
}

export interface EventGroup {
  id: number;
  market: string;
  venue: string;
  status: 'resolved' | 'unresolved';
  legs: Execution[];
  settlement_amount: string;
  opening_cost: string;
  closing_cash: string;
  fees: string;
  net_pnl: string;
  calculation: string[];
}

export interface Adjustment {
  id: number;
  date: string;
  amount: string;
  category: string;
  explanation: string;
  created_at: string;
}

export type ReconciliationStatus =
  | 'reconciled'
  | 'reconciled_timing'
  | 'unresolved'
  | 'missing_source';

export interface ReconciliationCheck {
  field: string;
  ours: string;
  reported: string;
  difference: string;
  status: string;
  note: string | null;
}

export interface DayDetail {
  date: string;
  summary: DaySummary;
  by_asset_category: BreakdownRow[];
  by_venue: BreakdownRow[];
  by_symbol: BreakdownRow[];
  executions: Execution[];
  lot_matches: LotMatch[];
  open_lots: OpenLot[];
  settlements: Settlement[];
  event_groups: EventGroup[];
  adjustments: Adjustment[];
  reconciliation: {
    status: ReconciliationStatus;
    checks: ReconciliationCheck[];
  };
}

export interface ImportResult {
  id: number;
  filename: string;
  sha256: string;
  file_type: string;
  status: 'imported' | 'duplicate' | 'failed';
  rows_imported: number;
  rows_skipped: number;
  rows_duplicate: number;
  warnings: string[];
}

export interface ImportSummary {
  id: number;
  filename: string;
  file_type: string;
  status: string;
  imported_at: string;
  rows_imported: number;
  rows_skipped: number;
  rows_duplicate: number;
  warning_count: number;
}

export interface ImportSection {
  name: string;
  rows: number;
  imported: number;
  skipped: number;
  duplicates: number;
  recognized_fields: string[];
  unknown_fields: string[];
}

export interface ImportReconciliationRow {
  scope: string;
  key: string;
  status: string;
  field: string;
  ours: string;
  reported: string;
  difference: string;
  note: string | null;
}

export interface ImportDetail {
  id: number;
  filename: string;
  sha256: string;
  file_type: string;
  status: string;
  imported_at: string;
  sections: ImportSection[];
  warnings: string[];
  reconciliation: ImportReconciliationRow[];
}

export interface AdjustmentInput {
  date: string;
  amount: string;
  category: string;
  explanation: string;
}

// ---------- Fetch helpers ----------

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

type Params = Record<string, string | number | undefined | null>;

function buildQuery(params?: Params): string {
  if (!params) return '';
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== '') {
      search.set(key, String(value));
    }
  }
  const qs = search.toString();
  return qs ? `?${qs}` : '';
}

async function parseError(res: Response): Promise<never> {
  let detail = `Request failed (${res.status})`;
  try {
    const body: unknown = await res.json();
    if (
      body &&
      typeof body === 'object' &&
      'detail' in body &&
      typeof (body as { detail: unknown }).detail === 'string'
    ) {
      detail = (body as { detail: string }).detail;
    }
  } catch {
    // keep default detail
  }
  throw new ApiError(res.status, detail);
}

export async function apiGet<T>(path: string, params?: Params): Promise<T> {
  const res = await fetch(`${path}${buildQuery(params)}`, {
    headers: { Accept: 'application/json' },
  });
  if (!res.ok) await parseError(res);
  return (await res.json()) as T;
}

export async function apiPostJson<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) await parseError(res);
  return (await res.json()) as T;
}

export async function apiPostForm<T>(path: string, form: FormData): Promise<T> {
  const res = await fetch(path, {
    method: 'POST',
    headers: { Accept: 'application/json' },
    body: form,
  });
  if (!res.ok) await parseError(res);
  return (await res.json()) as T;
}

export async function apiDelete(path: string): Promise<void> {
  const res = await fetch(path, { method: 'DELETE' });
  if (!res.ok) await parseError(res);
}

// ---------- Endpoint wrappers ----------

export function getMeta(): Promise<Meta> {
  return apiGet<Meta>('/api/meta');
}

export function getCalendar(
  year: number,
  month: number,
  filters: CalendarFilters,
): Promise<CalendarResponse> {
  return apiGet<CalendarResponse>('/api/calendar', { year, month, ...filters });
}

export function getDay(date: string, filters: CalendarFilters): Promise<DayDetail> {
  return apiGet<DayDetail>(`/api/days/${date}`, { ...filters });
}

export function getImports(): Promise<ImportSummary[]> {
  return apiGet<ImportSummary[]>('/api/imports');
}

export function getImportDetail(id: number): Promise<ImportDetail> {
  return apiGet<ImportDetail>(`/api/imports/${id}`);
}

export function uploadImport(file: File): Promise<ImportResult> {
  const form = new FormData();
  form.append('file', file);
  return apiPostForm<ImportResult>('/api/imports', form);
}

export function createAdjustment(input: AdjustmentInput): Promise<Adjustment> {
  return apiPostJson<Adjustment>('/api/adjustments', input);
}

export function deleteAdjustment(id: number): Promise<void> {
  return apiDelete(`/api/adjustments/${id}`);
}

/** Pick the metric-specific summary from a calendar response. */
export function summaryForMetric(
  data: CalendarResponse | undefined,
  metric: Metric,
): MetricSummary | undefined {
  if (!data) return undefined;
  if (metric === 'realized') return data.summary_realized ?? data.summary;
  if (metric === 'mtm') return data.summary_mtm ?? data.summary;
  return data.summary_settlement ?? data.summary;
}

/** Pick the metric-specific per-day P&L value. */
export function dayValueForMetric(day: CalendarDay, metric: Metric): string {
  if (metric === 'realized') return day.realized_pnl;
  if (metric === 'mtm') return day.mtm_pnl;
  return day.settlement_cash;
}
