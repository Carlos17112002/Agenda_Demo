import { describe, expect, test } from 'vitest';

import { BOOKING_STATUS_LABELS, formatMoney, formatPercent, parseAmount, weekdayLabel } from './format';

describe('formato', () => {
  test('formatea montos y porcentajes en español de Chile', () => {
    expect(formatMoney('12000.00')).toBe('$ 12.000');
    expect(formatMoney(1234.5)).toBe('$ 1.234,5');
    expect(formatPercent('37.50')).toBe('37,5 %');
  });

  test('acepta montos escritos y rechaza los puntos de miles', () => {
    expect(parseAmount(' 50000 ')).toBe('50000');
    expect(parseAmount('0')).toBe('0');
    expect(parseAmount('10,5')).toBe('10.5');
    expect(parseAmount('50.000')).toBeNull();
    expect(parseAmount('-1')).toBeNull();
    expect(parseAmount('')).toBeNull();
  });

  test('traduce estados y días', () => {
    expect(BOOKING_STATUS_LABELS.no_show).toBe('No asistió');
    expect(BOOKING_STATUS_LABELS.confirmed).toBe('Confirmada');
    expect(weekdayLabel(0)).toBe('Lunes');
  });
});
