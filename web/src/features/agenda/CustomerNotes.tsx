import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { ApiError } from '../../api/client';
import { queryKeys } from '../../api/queryKeys';
import { customersApi } from '../../api/runtime';
import type { UUID } from '../../api/types';
import { useAuth } from '../../auth/AuthProvider';
import { Button } from '../../components/ui/Button';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Textarea } from '../../components/ui/Field';
import { CustomerSummary } from '../customers/CustomerSummary';

/**
 * What the team knows about the customer of a booking. Inside another form it
 * must be `readOnly`: its editor is a form too.
 */
export function CustomerNotes({
  customerId,
  readOnly = false,
}: {
  customerId: UUID;
  readOnly?: boolean;
}) {
  const { company, can } = useAuth();
  const companyId = company?.id ?? '';
  const queryClient = useQueryClient();
  const canRead = can('customers.read');
  // null while reading; the text being written while editing.
  const [draft, setDraft] = useState<string | null>(null);
  const query = useQuery({
    queryKey: queryKeys.customer(companyId, customerId),
    queryFn: () => customersApi.get(customerId),
    enabled: Boolean(company) && canRead,
  });
  // Extra help: if it fails, the notes are still shown.
  const history = useQuery({
    queryKey: queryKeys.customerHistory(companyId, customerId),
    queryFn: () => customersApi.history(customerId),
    enabled: Boolean(company) && canRead,
  });
  const save = useMutation({
    mutationFn: (notes: string) => customersApi.update(customerId, { notes }),
    onSuccess: (customer) => {
      queryClient.setQueryData(queryKeys.customer(companyId, customerId), customer);
      void queryClient.invalidateQueries({ queryKey: ['customers', companyId] });
      setDraft(null);
    },
  });

  if (!canRead) return null;
  const customer = query.data;
  const tags = customer?.tags ?? [];

  return (
    <section
      aria-labelledby="customer-notes-title"
      className="mt-4 rounded-lg border border-line bg-surface p-3 text-sm"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 id="customer-notes-title" className="font-semibold text-ink">
          {readOnly && customer ? `Sobre ${customer.display_name}` : 'Sobre el cliente'}
        </h3>
        {customer && !readOnly && can('customers.write') && draft === null ? (
          <Button
            type="button"
            variant="ghost"
            onClick={() => {
              save.reset();
              setDraft(customer.notes);
            }}
          >
            {customer.notes ? 'Editar nota' : 'Agregar nota'}
          </Button>
        ) : null}
      </div>
      {query.isPending ? <p className="mt-1 text-muted">Cargando…</p> : null}
      {query.isError ? (
        <ErrorBanner
          message="No se pudieron cargar las notas del cliente."
          onRetry={() => void query.refetch()}
        />
      ) : null}
      {tags.length > 0 ? (
        <ul aria-label="Etiquetas del cliente" className="mt-2 flex flex-wrap gap-1">
          {tags.map((tag) => (
            <li key={tag} className="rounded-full border border-line px-2 py-0.5 text-xs text-muted">
              {tag}
            </li>
          ))}
        </ul>
      ) : null}
      <CustomerSummary summary={history.data?.booking_summary} />
      {customer && draft === null ? (
        <p className={`mt-2 whitespace-pre-line break-words ${customer.notes ? 'text-ink' : 'text-muted'}`}>
          {customer.notes || 'Sin notas.'}
        </p>
      ) : null}
      {draft !== null ? (
        <form
          className="mt-2"
          onSubmit={(event) => {
            event.preventDefault();
            save.mutate(draft.trim());
          }}
        >
          <Field
            label="Nota interna del cliente"
            htmlFor="booking-customer-notes"
            hint="Aparece en todas sus reservas. El cliente no la ve. Los datos de salud van en la ficha médica."
          >
            <Textarea
              id="booking-customer-notes"
              rows={3}
              maxLength={2000}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
            />
          </Field>
          {save.isError ? (
            <ErrorBanner
              message={save.error instanceof ApiError ? save.error.message : 'No se pudo guardar la nota.'}
            />
          ) : null}
          <div className="mt-2 flex gap-2">
            <Button type="submit" variant="secondary" loading={save.isPending} loadingLabel="Guardando…">
              Guardar nota
            </Button>
            <Button type="button" variant="ghost" onClick={() => setDraft(null)}>Volver</Button>
          </div>
        </form>
      ) : null}
    </section>
  );
}
