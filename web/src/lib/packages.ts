import type { PackageOption } from '../api/agenda';

export function sessionsLabel(count: number): string {
  return count === 1 ? '1 sesión' : `${count} sesiones`;
}

/** `2026-12-31` → `31-12-2026`, without shifting the day by time zone. */
export function formatExpiry(date: string): string {
  return date.split('-').reverse().join('-');
}

export function packageOptionLabel(option: PackageOption): string {
  const left = option.sessions_remaining === 1 ? 'queda' : 'quedan';
  const expiry = option.expires_on ? ` · vence ${formatExpiry(option.expires_on)}` : '';
  return `${option.name} · ${left} ${option.sessions_remaining} de ${option.session_count}${expiry}`;
}
