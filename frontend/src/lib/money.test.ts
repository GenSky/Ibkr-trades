import { describe, expect, it } from 'vitest';
import {
  compactMoney,
  formatMoney,
  formatSigned,
  intensityBucket,
  parseAmount,
  pnlBgClass,
  pnlClass,
  pnlTone,
} from './money';

describe('parseAmount', () => {
  it('parses decimal strings', () => {
    expect(parseAmount('125.50')).toBe(125.5);
    expect(parseAmount('-0.02')).toBe(-0.02);
  });
  it('is safe on empty/invalid input', () => {
    expect(parseAmount('')).toBe(0);
    expect(parseAmount(null)).toBe(0);
    expect(parseAmount(undefined)).toBe(0);
    expect(parseAmount('abc')).toBe(0);
  });
});

describe('formatMoney', () => {
  it('formats with grouping and two decimals, negative sign before $', () => {
    expect(formatMoney('1234.5')).toBe('$1,234.50');
    expect(formatMoney('-1234.5')).toBe('-$1,234.50');
    expect(formatMoney('0')).toBe('$0.00');
  });
});

describe('formatSigned', () => {
  it('adds explicit plus for positives', () => {
    expect(formatSigned('125.50')).toBe('+$125.50');
  });
  it('keeps minus for negatives', () => {
    expect(formatSigned('-210.00')).toBe('-$210.00');
  });
  it('shows zero without a sign', () => {
    expect(formatSigned('0.00')).toBe('$0.00');
  });
});

describe('compactMoney', () => {
  it('leaves values under 10K fully formatted', () => {
    expect(compactMoney('9999.99')).toBe('+$9,999.99');
    expect(compactMoney('-9999.99')).toBe('-$9,999.99');
  });
  it('compacts thousands at >= 10K', () => {
    expect(compactMoney('10000')).toBe('+$10K');
    expect(compactMoney('12345.67')).toBe('+$12.3K');
    expect(compactMoney('-45500')).toBe('-$45.5K');
  });
  it('compacts millions', () => {
    expect(compactMoney('2500000')).toBe('+$2.5M');
    expect(compactMoney('-1000000')).toBe('-$1M');
  });
});

describe('pnlTone / pnlClass', () => {
  it('classifies sign', () => {
    expect(pnlTone('5')).toBe('pos');
    expect(pnlTone('-5')).toBe('neg');
    expect(pnlTone('0')).toBe('flat');
    expect(pnlClass('5')).toContain('green');
    expect(pnlClass('-5')).toContain('red');
    expect(pnlClass('0')).toContain('zinc');
  });
});

describe('intensityBucket', () => {
  it('returns 0 for zero value or zero scale', () => {
    expect(intensityBucket(0, 100)).toBe(0);
    expect(intensityBucket(50, 0)).toBe(0);
  });
  it('buckets by quartile of the max', () => {
    expect(intensityBucket(10, 100)).toBe(1);
    expect(intensityBucket(25, 100)).toBe(1);
    expect(intensityBucket(26, 100)).toBe(2);
    expect(intensityBucket(50, 100)).toBe(2);
    expect(intensityBucket(75, 100)).toBe(3);
    expect(intensityBucket(76, 100)).toBe(4);
    expect(intensityBucket(100, 100)).toBe(4);
  });
  it('uses absolute values and clamps above the max', () => {
    expect(intensityBucket(-80, 100)).toBe(4);
    expect(intensityBucket(500, 100)).toBe(4);
  });
});

describe('pnlBgClass', () => {
  it('maps wins to green intensities and losses to red', () => {
    expect(pnlBgClass(100, 100, 100)).toBe('bg-green-500/45');
    expect(pnlBgClass(10, 100, 100)).toBe('bg-green-500/10');
    expect(pnlBgClass(-100, 100, 100)).toBe('bg-red-500/45');
    expect(pnlBgClass(-10, 100, 100)).toBe('bg-red-500/10');
    expect(pnlBgClass(0, 100, 100)).toBe('');
  });
});
