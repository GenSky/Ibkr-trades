/**
 * Money helpers. All amounts arrive from the API as exact decimal STRINGS.
 * We parse to number strictly for DISPLAY and color scaling — never for
 * arithmetic that ends up shown as a monetary value.
 */

const usd = new Intl.NumberFormat('en-US', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

/** Parse a decimal string for display/scaling purposes only. */
export function parseAmount(value: string | number | null | undefined): number {
  if (value == null || value === '') return 0;
  const n = typeof value === 'number' ? value : Number(value);
  return Number.isFinite(n) ? n : 0;
}

function absFormatted(n: number): string {
  return `$${usd.format(Math.abs(n))}`;
}

/** "$1,234.56" / "-$1,234.56" (no plus sign on positives). */
export function formatMoney(value: string | number | null | undefined): string {
  const n = parseAmount(value);
  return `${n < 0 ? '-' : ''}${absFormatted(n)}`;
}

/** "+$1,234.56" / "-$1,234.56" / "$0.00" (explicit sign on non-zero). */
export function formatSigned(value: string | number | null | undefined): string {
  const n = parseAmount(value);
  if (n > 0) return `+${absFormatted(n)}`;
  if (n < 0) return `-${absFormatted(n)}`;
  return absFormatted(0);
}

function trimTrailingZero(s: string): string {
  return s.endsWith('.0') ? s.slice(0, -2) : s;
}

/**
 * Compact signed money: values with |v| >= 10,000 collapse to "+$12.3K",
 * "-$1.2M"; smaller values fall back to formatSigned.
 */
export function compactMoney(value: string | number | null | undefined): string {
  const n = parseAmount(value);
  const abs = Math.abs(n);
  if (abs < 10_000) return formatSigned(n);
  const sign = n < 0 ? '-' : '+';
  if (abs >= 1_000_000) {
    return `${sign}$${trimTrailingZero((abs / 1_000_000).toFixed(1))}M`;
  }
  return `${sign}$${trimTrailingZero((abs / 1_000).toFixed(1))}K`;
}

export type PnlTone = 'pos' | 'neg' | 'flat';

export function pnlTone(value: string | number | null | undefined): PnlTone {
  const n = parseAmount(value);
  if (n > 0) return 'pos';
  if (n < 0) return 'neg';
  return 'flat';
}

/** Tailwind text color class for a P&L value. */
export function pnlClass(value: string | number | null | undefined): string {
  const tone = pnlTone(value);
  if (tone === 'pos') return 'text-green-400';
  if (tone === 'neg') return 'text-red-400';
  return 'text-zinc-400';
}

/**
 * Bucket a P&L value into 0..4 intensity steps relative to the month's
 * max win (or max loss magnitude). 0 = no activity / zero.
 */
export function intensityBucket(value: number, maxAbs: number): 0 | 1 | 2 | 3 | 4 {
  if (!value || !maxAbs || !Number.isFinite(value) || !Number.isFinite(maxAbs)) return 0;
  const ratio = Math.min(Math.abs(value) / Math.abs(maxAbs), 1);
  if (ratio <= 0.25) return 1;
  if (ratio <= 0.5) return 2;
  if (ratio <= 0.75) return 3;
  return 4;
}

const GREEN_BG = [
  '',
  'bg-green-500/10',
  'bg-green-500/20',
  'bg-green-500/30',
  'bg-green-500/45',
] as const;
const RED_BG = [
  '',
  'bg-red-500/10',
  'bg-red-500/20',
  'bg-red-500/30',
  'bg-red-500/45',
] as const;

/** Background class for a day cell given its value and the month scale. */
export function pnlBgClass(value: number, maxWin: number, maxLossAbs: number): string {
  if (value > 0) return GREEN_BG[intensityBucket(value, maxWin)];
  if (value < 0) return RED_BG[intensityBucket(value, maxLossAbs)];
  return '';
}

/** "66.7" -> "66.7%" */
export function formatPercent(value: string | number | null | undefined): string {
  if (value == null || value === '') return '—';
  return `${value}%`;
}
