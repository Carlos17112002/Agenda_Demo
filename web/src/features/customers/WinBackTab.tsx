import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import type { WinBackCustomer } from '../../api/customers';
import { queryKeys } from '../../api/queryKeys';
import { customersApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Select, Textarea } from '../../components/ui/Field';
import { Pagination } from '../../components/ui/Pagination';
import { Skeleton } from '../../components/ui/Skeleton';
import { WhatsAppLink } from '../../components/ui/WhatsAppLink';
import { bookingPageLink } from '../../lib/confirmLink';
import { fillWinBackMessage, whatsappLink } from '../../lib/whatsapp';

const PERIODS = [
  { days: 30, label: '30 días' },
  { days: 60, label: '60 días' },
  { days: 90, label: '3 meses' },
  { days: 180, label: '6 meses' },
];

export function WinBackTab() {
  const { company, bootstrap, can } = useAuth();
  const queryClient = useQueryClient();
  const companyId = company?.id ?? '';
  const [days, setDays] = useState(60);
  const [page, setPage] = useState(1);
  const [message, setMessage] = useState(() => {
    const invitation = company?.booking_url
      ? ` Puedes reservar aquí: ${bookingPageLink(company.booking_url)}`
      : '';
    return `Hola {nombre}, te extrañamos en ${company?.display_name || company?.name || ''}. ¿Te gustaría agendar una nueva cita?${invitation}`;
  });

  const params = { days, page };
  const query = useQuery({
    queryKey: queryKeys.winBack(companyId, params),
    queryFn: () => customersApi.winBack(params),
    enabled: Boolean(company),
  });

  const contact = useMutation({
    mutationFn: (customer: WinBackCustomer) => customersApi.markWinBackContact(customer.id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['win-back', companyId] }),
  });

  const timezone = bootstrap?.branches[0]?.timezone ?? 'America/Santiago';
  const formatDay = (value: string) =>
    new Intl.DateTimeFormat('es-CL', {
      timeZone: timezone,
      day: 'numeric',
      month: 'short',
      year: 'numeric',
    }).format(new Date(value));

  const customers = query.data?.results ?? [];

  return (
    <>
      <p className="mb-4 text-sm text-muted">
        Clientes que venían y no han vuelto, sin citas próximas ni compras recientes. WhatsApp se
        abre con el mensaje listo y tú decides si enviarlo. Para que alguien no aparezca aquí,
        agrégale la etiqueta «No contactar».
      </p>

      <div className="mb-4 grid gap-3 sm:grid-cols-[12rem_1fr]">
        <Field label="Sin venir hace más de" htmlFor="win-back-days">
          <Select
            id="win-back-days"
            value={days}
            onChange={(event) => {
              setDays(Number(event.target.value));
              setPage(1);
            }}
          >
            {PERIODS.map((period) => (
              <option key={period.days} value={period.days}>
                {period.label}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Mensaje" htmlFor="win-back-message">
          <Textarea
            id="win-back-message"
            rows={3}
            value={message}
            onChange={(event) => setMessage(event.target.value)}
          />
          <p className="mt-1 text-xs text-muted">
            Donde diga {'{nombre}'} aparecerá el nombre de cada cliente.
          </p>
        </Field>
      </div>

      {contact.isError ? (
        <ErrorBanner message="No se pudo anotar que le escribiste a este cliente." />
      ) : null}
      {query.isError ? (
        <ErrorBanner
          message="No se pudieron cargar los clientes por recuperar."
          onRetry={() => void query.refetch()}
        />
      ) : null}
      {query.isPending ? <Skeleton rows={5} /> : null}
      {query.isSuccess && customers.length === 0 ? (
        <EmptyState
          title="Nadie por recuperar"
          description="No hay clientes que hayan dejado de venir en este período."
        />
      ) : null}

      {customers.length > 0 ? (
        <>
          <ul className="divide-y divide-line rounded-lg border border-line bg-panel">
            {customers.map((customer) => {
              const href = whatsappLink(
                customer.phone,
                fillWinBackMessage(message, customer.first_name),
              );
              return (
                <li
                  key={customer.id}
                  className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm"
                >
                  <div className="min-w-0">
                    <p className="font-medium text-ink">{customer.display_name}</p>
                    <p className="text-muted">
                      Última cita: {formatDay(customer.last_booking_at)} ·{' '}
                      {customer.last_service_name}
                    </p>
                    {customer.win_back_contacted_at ? (
                      <p className="text-xs text-muted">
                        WhatsApp abierto el {formatDay(customer.win_back_contacted_at)}
                      </p>
                    ) : null}
                  </div>
                  {href ? (
                    <WhatsAppLink
                      href={href}
                      aria-label={`Escribir a ${customer.display_name} por WhatsApp`}
                      onClick={() => {
                        if (can('customers.write')) contact.mutate(customer);
                      }}
                    >
                      Escribir por WhatsApp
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
