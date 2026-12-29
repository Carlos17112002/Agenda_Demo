import type { CustomerBookingSummary } from '../../api/customers';

const count = (total: number, one: string, many: string) => `${total} ${total === 1 ? one : many}`;

/** How often the customer comes, misses or cancels. */
export function CustomerSummary({ summary }: { summary?: CustomerBookingSummary | null }) {
  if (!summary) return null;
  return (
    <ul aria-label="Resumen de reservas" className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm">
      <li className="text-ink">{count(summary.visits, 'visita', 'visitas')}</li>
      <li className={summary.no_shows > 0 ? 'font-semibold text-danger' : 'text-muted'}>
        {count(summary.no_shows, 'ausencia', 'ausencias')}
      </li>
      <li className="text-muted">{count(summary.canceled, 'cancelación', 'cancelaciones')}</li>
    </ul>
  );
}
