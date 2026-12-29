import type { Booking } from '../../api/agenda';

/** Flags bookings whose attendance nobody has confirmed yet. */
export function PendingMark({ booking, compact = false }: { booking: Booking; compact?: boolean }) {
  if (booking.status !== 'scheduled') return null;
  if (compact) {
    return (
      <span title="Sin confirmar" className="mr-1 text-status-scheduled-fg">
        <span aria-hidden="true">○</span>
        <span className="sr-only">Sin confirmar. </span>
      </span>
    );
  }
  return (
    <span className="ml-1 rounded bg-status-scheduled-bg px-1 text-[10px] font-semibold text-status-scheduled-fg">
      Sin confirmar
    </span>
  );
}
