import { describe, expect, test } from 'vitest';

import { bookingMessage, fillWinBackMessage, whatsappLink, whatsappNumber } from './whatsapp';

describe('whatsappNumber', () => {
  test.each([
    ['+56 9 1234 5678', '56912345678'],
    ['912345678', '56912345678'],
    ['09 1234 5678', '56912345678'],
    ['56912345678', '56912345678'],
    ['0056 9 1234 5678', '56912345678'],
    ['+54 9 11 2345-6789', '5491123456789'],
  ])('%s se convierte en %s', (phone, expected) => {
    expect(whatsappNumber(phone)).toBe(expected);
  });

  test.each(['', 'sin teléfono', '1234567', '12345678', '+56 9 1234', '+1234567890123456'])(
    '%s no sirve para WhatsApp',
    (phone) => {
      expect(whatsappNumber(phone)).toBeNull();
      expect(whatsappLink(phone, 'Hola')).toBeNull();
    },
  );
});

test('el enlace lleva el mensaje codificado', () => {
  const link = new URL(whatsappLink('912345678', 'Hola Ana & Luis\n¿Vienes?')!);
  expect(link.origin + link.pathname).toBe('https://wa.me/56912345678');
  expect(link.searchParams.get('text')).toBe('Hola Ana & Luis\n¿Vienes?');
});

test('el recordatorio usa la hora de la sucursal', () => {
  const booking = {
    customerName: 'Ana Díaz',
    companyName: 'Estudio Aurora',
    serviceName: 'Corte',
    branchName: 'Providencia',
    startAt: '2026-11-12T13:00:00Z',
    timezone: 'America/Santiago',
    confirmUrl: '',
  };
  const message = bookingMessage(booking);
  expect(message).toMatch(/Corte, jueves,? 12 de noviembre a las 10:00, en Providencia\./);
  expect(message).not.toContain('Confirma');
  expect(bookingMessage({ ...booking, confirmUrl: 'https://x.test/c' })).toContain(
    'Confirma tu asistencia aquí: https://x.test/c',
  );
});

test('reemplaza el nombre todas las veces', () => {
  expect(fillWinBackMessage('Hola {nombre}. ¿Vuelves, {NOMBRE}?', 'Ana')).toBe(
    'Hola Ana. ¿Vuelves, Ana?',
  );
});
