import type { ReactNode } from 'react';

export type BadgeTone =
  | 'scheduled'
  | 'confirmed'
  | 'completed'
  | 'canceled'
  | 'no_show'
  | 'active'
  | 'inactive';

const tones: Record<BadgeTone, string> = {
  scheduled: 'bg-status-scheduled-bg text-status-scheduled-fg',
  confirmed: 'bg-status-confirmed-bg text-status-confirmed-fg',
  completed: 'bg-status-completed-bg text-status-completed-fg',
  canceled: 'bg-status-canceled-bg text-status-canceled-fg',
  no_show: 'bg-status-noshow-bg text-status-noshow-fg',
  active: 'bg-success-soft text-success',
  inactive: 'bg-status-completed-bg text-status-completed-fg',
};

export function Badge({ tone, children }: { tone: BadgeTone; children: ReactNode }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold tracking-wide ${tones[tone]}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" aria-hidden="true" />
      {children}
    </span>
  );
}
