import { describe, expect, test } from 'vitest';

import {
  dateTimeLocalToISO,
  formatTime,
  isoToDateTimeLocal,
  monthGridDays,
  monthRange,
  shiftDate,
  shiftMonth,
  todayInZone,
  weekRange,
} from './dates';

describe('fechas de agenda', () => {
  test('calcula el día local de la sucursal y no el UTC', () => {
    expect(todayInZone('America/Santiago', new Date('2026-11-12T02:00:00Z'))).toBe('2026-11-11');
    expect(todayInZone('America/Santiago', new Date('2026-11-11T12:00:00Z'))).toBe('2026-11-11');
  });

  test('la semana corre de lunes a domingo', () => {
    expect(weekRange('2026-11-11')).toEqual({ date_from: '2026-11-09', date_to: '2026-11-15' });
    expect(weekRange('2026-11-15')).toEqual({ date_from: '2026-11-09', date_to: '2026-11-15' });
  });

  test('calcula el rango y la cuadrícula mensual de lunes a domingo', () => {
    expect(monthRange('2026-02-12')).toEqual({ date_from: '2026-02-01', date_to: '2026-02-28' });
    expect(monthGridDays('2026-02-12')).toEqual([
      '2026-01-26', '2026-01-27', '2026-01-28', '2026-01-29', '2026-01-30', '2026-01-31', '2026-02-01',
      '2026-02-02', '2026-02-03', '2026-02-04', '2026-02-05', '2026-02-06', '2026-02-07', '2026-02-08',
      '2026-02-09', '2026-02-10', '2026-02-11', '2026-02-12', '2026-02-13', '2026-02-14', '2026-02-15',
      '2026-02-16', '2026-02-17', '2026-02-18', '2026-02-19', '2026-02-20', '2026-02-21', '2026-02-22',
      '2026-02-23', '2026-02-24', '2026-02-25', '2026-02-26', '2026-02-27', '2026-02-28', '2026-03-01',
    ]);
    expect(shiftMonth('2026-12-31', 1)).toBe('2027-01-01');
  });

  test('desplaza días cruzando meses', () => {
    expect(shiftDate('2026-11-30', 1)).toBe('2026-12-01');
    expect(shiftDate('2026-01-01', -1)).toBe('2025-12-31');
  });

  test('convierte hora local de verano e invierno a UTC', () => {
    expect(dateTimeLocalToISO('2026-01-15T10:00', 'America/Santiago')).toBe(
      '2026-01-15T13:00:00.000Z',
    );
    expect(dateTimeLocalToISO('2026-07-15T10:00', 'America/Santiago')).toBe(
      '2026-07-15T14:00:00.000Z',
    );
  });

  test('convierte un instante UTC a hora local de la sucursal', () => {
    expect(isoToDateTimeLocal('2026-01-15T13:00:00Z', 'America/Santiago')).toBe('2026-01-15T10:00');
    expect(formatTime('2026-07-15T14:00:00Z', 'America/Santiago')).toBe('10:00');
  });
});
