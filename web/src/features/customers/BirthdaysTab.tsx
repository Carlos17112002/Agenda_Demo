import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import type { BirthdayCustomer } from '../../api/customers';
import { queryKeys } from '../../api/queryKeys';
import { customersApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Select, Textarea } from '../../components/ui/Field';
import { Pagination } from '../../components/ui/Pagination';
import { Skeleton } from '../../components/ui/Skeleton';
import { WhatsAppLink } from '../../components/ui/WhatsAppLink';
import { todayInZone } from '../../lib/dates';
import { fillCustomerName, whatsappLink } from '../../lib/whatsapp';

const PERIODS = [
  { days: 0, label: 'Hoy' },
  { days: 7, label: 'Próximos 7 días' },
  { days: 30, label: 'Próximos 30 días' },
];

// The API counts birthdays with this time zone.
const API_ZONE = 'America/Santiago';

function formatBirthday(day: string): string {
  if (day === todayInZone(API_ZONE)) return 'Hoy';
  return new Intl.DateTimeFormat('es-CL', {
    timeZone: 'UTC', weekday: 'long', day: 'numeric', month: 'long',
  }).format(new Date(`${day}T00:00:00Z`));
}

export function BirthdaysTab() {
  const { company, can } = useAuth();
  const queryClient = useQueryClient();
  const companyId = company?.id ?? '';
  const [days, setDays] = useState(7);
  const [page, setPage] = useState(1);
  const [message, setMessage] = useState(
    () => `¡Feliz cumpleaños, {nombre}! Que tengas un gran día. Un abrazo de todo el equipo de ${
      company?.display_name || company?.name || ''}.`,
  );
  const params = { days, page };
  const query = useQuery({
    queryKey: queryKeys.birthdays(companyId, params),
    queryFn: () => customersApi.birthdays(params),
    enabled: Boolean(company),
  });
  const greet = useMutation({
    mutationFn: (customer: BirthdayCustomer) => customersApi.markBirthdayGreeting(customer.id),
    onSuccess: () => queryClient.invalidateQueries({
      queryKey: ['customers', companyId, 'birthdays'],
    }),
  });
  const customers = query.data?.results ?? [];

  return (
    <>
      <p className="mb-4 text-sm text-muted">
        Aparecen los clientes con fecha de nacimiento en su ficha. WhatsApp se abre con el saludo
        listo y tú decides si enviarlo. Quienes tienen la etiqueta «No contactar» no aparecen.
      </p>
      <div className="mb-4 grid gap-3 sm:grid-cols-[14rem_1fr]">
        <Field label="Cumpleaños" htmlFor="birthday-days">
          <Select
            id="birthday-days"
            value={days}
            onChange={(event) => {
              setDays(Number(event.target.value));
              setPage(1);
            }}
          >
            {PERIODS.map((period) => (
              <option key={period.days} value={period.days}>{period.label}</option>
            ))}
          </Select>
        </Field>
        <Field label="Saludo" htmlFor="birthday-message">
          <Textarea
            id="birthday-message"
            rows={3}
            value={message}
            onChange={(event) => setMessage(event.target.value)}
          />
          <p className="mt-1 text-xs text-muted">
            Donde diga {'{nombre}'} aparecerá el nombre de cada cliente.
          </p>
        </Field>
      </div>

      {greet.isError ? (
        <ErrorBanner message="No se pudo anotar que saludaste a este cliente." />
      ) : null}
      {query.isError ? (
        <ErrorBanner
          message="No se pudieron cargar los cumpleaños."
          onRetry={() => void query.refetch()}
        />
      ) : null}
      {query.isPending ? <Skeleton rows={5} /> : null}
      {query.isSuccess && customers.length === 0 ? (
        <EmptyState
          title="Sin cumpleaños"
          description="Nadie está de cumpleaños en este período. Revisa que los clientes tengan su fecha de nacimiento."
        />
      ) : null}
      {customers.length > 0 ? (
        <>
          <ul className="divide-y divide-line rounded-lg border border-line bg-panel">
            {customers.map((customer) => {
              const href = whatsappLink(
                customer.phone, fillCustomerName(message, customer.first_name),
              );
              return (
                <li
                  key={customer.id}
                  className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm"
                >
                  <div className="min-w-0">
                    <p className="font-medium text-ink">{customer.display_name}</p>
                    <p className="text-muted first-letter:uppercase">
                      {formatBirthday(customer.birthday)}
                    </p>
                    {customer.greeted_at ? (
                      <p className="text-xs text-muted">Ya se abrió el saludo por WhatsApp</p>
                    ) : null}
                  </div>
                  {href ? (
                    <WhatsAppLink
                      href={href}
                      aria-label={`Saludar a ${customer.display_name} por WhatsApp`}
                      onClick={() => {
                        if (can('customers.write')) greet.mutate(customer);
                      }}
                    >
                      Saludar por WhatsApp
                    </WhatsAppLink>
                  ) : (
                    <span className="text-muted">Sin teléfono válido</span>
                  )}
                </li>
              );
            })}
          </ul>
          <Pagination page={page} count={query.data?.count ?? 0} onPage={setPage} />
        </>
      ) : null}
    </>
  );
}
