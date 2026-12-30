import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { ApiError } from '../../api/client';
import type { Customer, CustomerListParams } from '../../api/customers';
import { customersApi } from '../../api/runtime';
import { queryKeys } from '../../api/queryKeys';
import { useAuth } from '../../auth/AuthProvider';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { ConfirmDialog } from '../../components/ui/Dialog';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input, Select } from '../../components/ui/Field';
import { PageHeader } from '../../components/ui/PageHeader';
import { Pagination } from '../../components/ui/Pagination';
import { Skeleton } from '../../components/ui/Skeleton';
import { useDebouncedValue } from '../../lib/useDebouncedValue';
import { BirthdaysTab } from './BirthdaysTab';
import { CustomerFormDialog } from './CustomerFormDialog';
import { CustomerHistoryDialog } from './CustomerHistoryDialog';
import { CustomerPackagesDialog } from './CustomerPackagesDialog';
import { CustomerMedicalRecordDialog } from './CustomerMedicalRecordDialog';
import { FrequentTab } from './FrequentTab';
import { WinBackTab } from './WinBackTab';

type Tab = 'directory' | 'birthdays' | 'frequent' | 'win-back';

const BASE_TABS: { value: Tab; label: string }[] = [
  { value: 'directory', label: 'Directorio' },
  { value: 'birthdays', label: 'Cumpleaños' },
];
// Built from bookings, so they need permission to read them.
const VISIT_TABS: { value: Tab; label: string }[] = [
  { value: 'frequent', label: 'Frecuentes' },
  { value: 'win-back', label: 'Por recuperar' },
];

export function CustomersPage() {
  const { company, can, hasFeature } = useAuth();
  const queryClient = useQueryClient();
  const canWrite = can('customers.write');

  const canSeeVisits = can('bookings.read') && hasFeature('bookings');
  const tabs = canSeeVisits ? [...BASE_TABS, ...VISIT_TABS] : BASE_TABS;

  const [tab, setTab] = useState<Tab>('directory');
  const [search, setSearch] = useState('');
  const [tagFilter, setTagFilter] = useState('');
  const debouncedSearch = useDebouncedValue(search, 300);
  const [activeFilter, setActiveFilter] = useState<'' | 'true' | 'false'>('');
  const [page, setPage] = useState(1);
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<Customer | null>(null);
  const [history, setHistory] = useState<Customer | null>(null);
  const [packagesCustomer, setPackagesCustomer] = useState<Customer | null>(null);
  const [medicalRecordCustomer, setMedicalRecordCustomer] = useState<Customer | null>(null);
  const [pendingToggle, setPendingToggle] = useState<Customer | null>(null);

  const params: CustomerListParams = {
    search: debouncedSearch || undefined,
    tag: tagFilter.trim() || undefined,
    active: activeFilter === '' ? undefined : activeFilter === 'true',
    page,
    ordering: 'last_name',
  };

  const query = useQuery({
    queryKey: queryKeys.customers(company?.id ?? '', params),
    queryFn: () => customersApi.list(params),
    enabled: Boolean(company),
  });

  const toggle = useMutation({
    mutationFn: (customer: Customer) => customersApi.setActive(customer.id, !customer.active),
    onSuccess: () => {
      setPendingToggle(null);
      void queryClient.invalidateQueries({ queryKey: ['customers', company?.id ?? ''] });
    },
  });

  function openCreate() {
    setEditing(null);
    setFormOpen(true);
  }

  function openEdit(customer: Customer) {
    setEditing(customer);
    setFormOpen(true);
  }

  const customers = query.data?.results ?? [];
  const toggleError =
    toggle.error instanceof ApiError
      ? toggle.error.message
      : toggle.error
        ? 'No se pudo actualizar el cliente.'
        : null;

  return (
    <section>
      <PageHeader
        title="Clientes"
        description="Directorio de clientes de la empresa con su historial de reservas."
        actions={canWrite ? <Button onClick={openCreate}>Nuevo cliente</Button> : null}
      />

      <div role="tablist" aria-label="Clientes" className="mb-4 flex flex-wrap gap-2 border-b border-line">
        {tabs.map((item, index) => (
          <button
            key={item.value}
            type="button"
            role="tab"
            id={`customers-tab-${item.value}`}
            aria-selected={tab === item.value}
            aria-controls={`customers-panel-${item.value}`}
            tabIndex={tab === item.value ? 0 : -1}
            onClick={() => setTab(item.value)}
            onKeyDown={(event) => {
              if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') return;
              event.preventDefault();
              const step = event.key === 'ArrowRight' ? 1 : -1;
              const next = tabs[(index + step + tabs.length) % tabs.length];
              setTab(next.value);
              window.document.getElementById(`customers-tab-${next.value}`)?.focus();
            }}
            className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand ${
              tab === item.value
                ? 'border-brand text-ink'
                : 'border-transparent text-muted hover:text-ink'
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      {canSeeVisits && tab === 'win-back' ? (
        <div role="tabpanel" id="customers-panel-win-back" aria-labelledby="customers-tab-win-back">
          <WinBackTab key={company?.id} />
        </div>
      ) : canSeeVisits && tab === 'frequent' ? (
        <div role="tabpanel" id="customers-panel-frequent" aria-labelledby="customers-tab-frequent">
          <FrequentTab key={company?.id} />
        </div>
      ) : tab === 'birthdays' ? (
        <div role="tabpanel" id="customers-panel-birthdays" aria-labelledby="customers-tab-birthdays">
          <BirthdaysTab key={company?.id} />
        </div>
      ) : (
        <div
          role="tabpanel"
          id="customers-panel-directory"
          aria-labelledby="customers-tab-directory"
        >
          <div className="mb-4 grid gap-3 sm:grid-cols-[1fr_12rem_16rem]">
            <Field label="Buscar" htmlFor="customer-search">
              <Input
                id="customer-search"
                type="search"
                placeholder="Nombre, correo, teléfono o documento"
                value={search}
                onChange={(event) => {
                  setSearch(event.target.value);
                  setPage(1);
                }}
              />
            </Field>
            <Field label="Estado" htmlFor="customer-active">
              <Select
                id="customer-active"
                value={activeFilter}
                onChange={(event) => {
                  setActiveFilter(event.target.value as '' | 'true' | 'false');
                  setPage(1);
                }}
              >
                <option value="">Todos</option>
                <option value="true">Activos</option>
                <option value="false">Inactivos</option>
              </Select>
            </Field>
            <Field label="Etiqueta exacta" htmlFor="customer-tag">
              <Input
                id="customer-tag"
                placeholder="Frecuente"
                value={tagFilter}
                onChange={(event) => {
                  setTagFilter(event.target.value);
                  setPage(1);
                }}
              />
            </Field>
          </div>

          {toggleError ? <ErrorBanner message={toggleError} /> : null}
          {query.isError ? (
            <ErrorBanner message="No se pudieron cargar los clientes." onRetry={() => void query.refetch()} />
          ) : null}
          {query.isPending ? <Skeleton rows={5} /> : null}

          {query.isSuccess && customers.length === 0 ? (
            <EmptyState
              title="Sin clientes"
              description={
                debouncedSearch || activeFilter
                  ? 'No hay clientes que coincidan con los filtros.'
                  : 'Crea el primer cliente para asociarlo a reservas.'
              }
              action={canWrite ? <Button onClick={openCreate}>Nuevo cliente</Button> : undefined}
            />
          ) : null}

          {customers.length > 0 ? (
            <>
              <div className="overflow-x-auto rounded-lg border border-line bg-panel">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-line text-xs uppercase tracking-wide text-muted">
                    <tr>
                      <th scope="col" className="whitespace-nowrap px-4 py-3">
                        Cliente
                      </th>
                      <th scope="col" className="whitespace-nowrap px-4 py-3">
                        Contacto
                      </th>
                      <th scope="col" className="whitespace-nowrap px-4 py-3">
                        Documento
                      </th>
                      <th scope="col" className="whitespace-nowrap px-4 py-3">
                        Etiquetas
                      </th>
                      <th scope="col" className="whitespace-nowrap px-4 py-3">
                        Estado
                      </th>
                      <th scope="col" className="whitespace-nowrap px-4 py-3 text-right">
                        Acciones
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {customers.map((customer) => (
                      <tr key={customer.id}>
                        <td className="whitespace-nowrap px-4 py-3 font-medium text-ink">{customer.display_name}</td>
                        <td className="whitespace-nowrap px-4 py-3 text-muted">
                          <span className="block">{customer.email || 'Sin correo'}</span>
                          <span className="block text-xs">{customer.phone || 'Sin teléfono'}</span>
                          {customer.preferred_worker_name ? (
                            <span className="block text-xs">Habitual: {customer.preferred_worker_name}</span>
                          ) : null}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3 text-muted">{customer.document_id || '—'}</td>
                        <td className="px-4 py-3">
                          <div className="flex max-w-56 flex-wrap gap-1">
                            {(customer.tags ?? []).length > 0
                              ? (customer.tags ?? []).map((tag) => (
                                  <span key={tag} className="rounded-full border border-line px-2 py-0.5 text-xs text-muted">
                                    {tag}
                                  </span>
                                ))
                              : <span className="text-muted">—</span>}
                          </div>
                        </td>
                        <td className="whitespace-nowrap px-4 py-3">
                          <Badge tone={customer.active ? 'active' : 'inactive'}>
                            {customer.active ? 'Activo' : 'Inactivo'}
                          </Badge>
                        </td>
                        <td className="whitespace-nowrap px-4 py-3">
                          <div className="flex justify-end gap-1">
                            {can('customers.read') ? (
                              <Button variant="ghost" onClick={() => setHistory(customer)}>
                                Historial
                              </Button>
                            ) : null}
                            {can('sales.read') && hasFeature('sales') ? (
                              <Button variant="ghost" onClick={() => setPackagesCustomer(customer)}>
                                Planes
                              </Button>
                            ) : null}
                            {can('customers.medical.read') ||
                            can('customers.medical.write') ||
                            can('customers.assigned.read') ? (
                              <Button variant="ghost" onClick={() => setMedicalRecordCustomer(customer)}>
                                Ficha médica
                              </Button>
                            ) : null}
                            {canWrite ? (
                              <>
                                <Button variant="ghost" onClick={() => openEdit(customer)}>
                                  Editar
                                </Button>
                                <Button variant="ghost" onClick={() => setPendingToggle(customer)}>
                                  {customer.active ? 'Desactivar' : 'Reactivar'}
                                </Button>
                              </>
                            ) : null}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination page={page} count={query.data?.count ?? 0} onPage={setPage} />
            </>
          ) : null}
        </div>
      )}

      {formOpen ? (
        <CustomerFormDialog
          open
          customer={editing}
          onOpenChange={(next) => {
            if (!next) setFormOpen(false);
          }}
          onSaved={() => {
            void queryClient.invalidateQueries({ queryKey: ['customers', company?.id ?? ''] });
          }}
        />
      ) : null}

      <CustomerHistoryDialog customer={history} onClose={() => setHistory(null)} />
      {packagesCustomer ? (
        <CustomerPackagesDialog
          customer={packagesCustomer}
          onClose={() => setPackagesCustomer(null)}
        />
      ) : null}
      <CustomerMedicalRecordDialog
        customer={medicalRecordCustomer}
        onClose={() => setMedicalRecordCustomer(null)}
      />

      <ConfirmDialog
        open={Boolean(pendingToggle)}
        onOpenChange={(next) => {
          if (!next) setPendingToggle(null);
        }}
        title={pendingToggle?.active ? 'Desactivar cliente' : 'Reactivar cliente'}
        description={
          pendingToggle
            ? `${pendingToggle.active ? 'El cliente dejará de aparecer' : 'El cliente volverá a aparecer'} en las búsquedas y nuevas reservas. Su historial se conserva.`
            : ''
        }
        confirmLabel={pendingToggle?.active ? 'Desactivar' : 'Reactivar'}
        danger={Boolean(pendingToggle?.active)}
        loading={toggle.isPending}
        onConfirm={() => {
          if (pendingToggle) toggle.mutate(pendingToggle);
        }}
      />
    </section>
  );
}
