import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { ApiError } from '../../api/client';
import type { SessionPackage, SessionPackageInput } from '../../api/packages';
import { queryKeys } from '../../api/queryKeys';
import { packagesApi, servicesApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Dialog } from '../../components/ui/Dialog';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input } from '../../components/ui/Field';
import { Skeleton } from '../../components/ui/Skeleton';
import { formatMoney } from '../../lib/format';

const EMPTY = { name: '', sessions: '10', price: '', validity: '', services: [] as string[] };

function messageOf(error: unknown): string {
  return error instanceof ApiError ? error.message : 'No se pudo guardar el plan.';
}

function isWhole(value: string, min: number, max: number): boolean {
  const number = Number(value);
  return value.trim() !== '' && Number.isInteger(number) && number >= min && number <= max;
}

export function PackagesDialog({
  open,
  canWrite,
  onOpenChange,
}: {
  open: boolean;
  canWrite: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const { company } = useAuth();
  const companyId = company?.id ?? '';
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<SessionPackage | null>(null);
  const [form, setForm] = useState(EMPTY);
  const [formError, setFormError] = useState('');

  const query = useQuery({
    queryKey: queryKeys.sessionPackages(companyId),
    queryFn: () => packagesApi.listAll(),
    enabled: open && Boolean(company),
  });
  const servicesQuery = useQuery({
    queryKey: [...queryKeys.services(companyId, { active: true }), 'all'],
    queryFn: () => servicesApi.listAll({ active: true, ordering: 'name' }),
    enabled: open && canWrite && Boolean(company),
  });
  const plans = query.data ?? [];

  const options = (servicesQuery.data ?? []).map(({ id, name }) => ({ id, name }));
  // A plan may include services that were deactivated later; keep them visible to edit it.
  editing?.services.forEach((id, index) => {
    if (servicesQuery.isSuccess && !options.some((option) => option.id === id)) {
      options.push({ id, name: `${editing.service_names[index]} (inactivo)` });
    }
  });

  function resetForm() {
    setEditing(null);
    setForm(EMPTY);
    setFormError('');
  }

  const save = useMutation({
    mutationFn: ({ id, input }: { id?: string; input: Partial<SessionPackageInput> }) =>
      id ? packagesApi.update(id, input) : packagesApi.create(input as SessionPackageInput),
    onSuccess: () => {
      resetForm();
      void queryClient.invalidateQueries({ queryKey: queryKeys.sessionPackages(companyId) });
    },
    onError: (error) => setFormError(messageOf(error)),
  });

  function startEdit(plan: SessionPackage) {
    setEditing(plan);
    setForm({
      name: plan.name,
      sessions: String(plan.session_count),
      price: String(Number(plan.price)),
      validity: plan.validity_days === null ? '' : String(plan.validity_days),
      services: plan.services,
    });
    setFormError('');
  }

  function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const price = form.price.trim().replace(',', '.');
    if (!form.name.trim()) {
      setFormError('Ingresa el nombre del plan.');
      return;
    }
    if (!isWhole(form.sessions, 1, 200)) {
      setFormError('Las sesiones deben ser un número entero entre 1 y 200.');
      return;
    }
    if (!/^\d+(\.\d{1,2})?$/.test(price)) {
      setFormError('Ingresa el precio total del plan, sin puntos de miles.');
      return;
    }
    if (form.validity.trim() !== '' && !isWhole(form.validity, 1, 1825)) {
      setFormError('Los días de vigencia deben ser un número entero entre 1 y 1825.');
      return;
    }
    if (form.services.length === 0) {
      setFormError('Marca al menos un servicio.');
      return;
    }
    setFormError('');
    save.mutate({
      id: editing?.id,
      input: {
        name: form.name.trim(),
        session_count: Number(form.sessions),
        price,
        validity_days: form.validity.trim() === '' ? null : Number(form.validity),
        services: form.services,
        ...(editing ? {} : { active: true }),
      },
    });
  }

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="Planes de sesiones"
      description="Vende varias sesiones juntas y descuéntalas en cada cita. Los planes se venden desde la ficha del cliente."
      wide
    >
      {canWrite ? (
        <form
          className="mb-4 grid gap-3 rounded-lg border border-line p-4 sm:grid-cols-3"
          onSubmit={submit}
          noValidate
        >
          <Field label="Nombre del plan" htmlFor="package-name" className="sm:col-span-3">
            <Input
              id="package-name"
              maxLength={160}
              placeholder="10 sesiones de láser"
              value={form.name}
              onChange={(event) => setForm({ ...form, name: event.target.value })}
            />
          </Field>
          <Field label="Sesiones" htmlFor="package-sessions">
            <Input
              id="package-sessions"
              type="number"
              min={1}
              max={200}
              value={form.sessions}
              onChange={(event) => setForm({ ...form, sessions: event.target.value })}
            />
          </Field>
          <Field label="Precio total" htmlFor="package-price">
            <Input
              id="package-price"
              inputMode="decimal"
              value={form.price}
              onChange={(event) => setForm({ ...form, price: event.target.value })}
            />
          </Field>
          <Field
            label="Vigencia en días"
            htmlFor="package-validity"
            hint="Déjalo vacío si no vence."
          >
            <Input
              id="package-validity"
              type="number"
              min={1}
              max={1825}
              value={form.validity}
              onChange={(event) => setForm({ ...form, validity: event.target.value })}
            />
          </Field>
          <fieldset className="sm:col-span-3">
            <legend className="mb-2 text-sm font-medium text-ink">Servicios incluidos</legend>
            {servicesQuery.isError ? (
              <ErrorBanner
                message="No se pudieron cargar los servicios."
                onRetry={() => void servicesQuery.refetch()}
              />
            ) : null}
            {servicesQuery.isSuccess && options.length === 0 ? (
              <p className="text-xs text-muted">Primero crea un servicio.</p>
            ) : null}
            <div className="flex max-h-40 flex-wrap gap-3 overflow-y-auto">
              {options.map((service) => (
                <label key={service.id} className="flex items-center gap-2 text-sm text-ink">
                  <input
                    type="checkbox"
                    className="h-4 w-4 accent-brand"
                    checked={form.services.includes(service.id)}
                    onChange={(event) =>
                      setForm({
                        ...form,
                        services: event.target.checked
                          ? [...form.services, service.id]
                          : form.services.filter((id) => id !== service.id),
                      })
                    }
                  />
                  {service.name}
                </label>
              ))}
            </div>
          </fieldset>
          {editing ? (
            <p className="text-xs text-muted sm:col-span-3">
              Los cambios valen para las próximas ventas. Los planes ya vendidos no cambian.
            </p>
          ) : null}
          {formError ? (
            <div className="sm:col-span-3">
              <ErrorBanner message={formError} />
            </div>
          ) : null}
          <div className="flex gap-2 sm:col-span-3">
            <Button type="submit" loading={save.isPending} loadingLabel="Guardando…">
              {editing ? 'Guardar cambios' : 'Agregar plan'}
            </Button>
            {editing ? (
              <Button type="button" variant="secondary" onClick={resetForm}>
                Cancelar edición
              </Button>
            ) : null}
          </div>
        </form>
      ) : null}

      {query.isError ? (
        <ErrorBanner
          message="No se pudieron cargar los planes."
          onRetry={() => void query.refetch()}
        />
      ) : null}
      {query.isPending ? <Skeleton rows={3} /> : null}
      {query.isSuccess && plans.length === 0 ? (
        <p className="py-5 text-center text-sm text-muted">Todavía no hay planes.</p>
      ) : null}

      {plans.length > 0 ? (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-line text-xs uppercase tracking-wide text-muted">
              <tr>
                <th scope="col" className="py-2 pr-3">Plan</th>
                <th scope="col" className="py-2 pr-3">Sesiones</th>
                <th scope="col" className="py-2 pr-3">Precio</th>
                <th scope="col" className="py-2 pr-3">Vigencia</th>
                <th scope="col" className="py-2 pr-3">Estado</th>
                {canWrite ? <th scope="col" className="py-2 text-right">Acciones</th> : null}
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {plans.map((plan) => (
                <tr key={plan.id}>
                  <td className="py-2 pr-3">
                    <span className="block font-medium text-ink">{plan.name}</span>
                    <span className="block text-xs text-muted">{plan.service_names.join(', ')}</span>
                  </td>
                  <td className="py-2 pr-3 text-muted">{plan.session_count}</td>
                  <td className="whitespace-nowrap py-2 pr-3 text-muted">{formatMoney(plan.price)}</td>
                  <td className="whitespace-nowrap py-2 pr-3 text-muted">
                    {plan.validity_days === null ? 'No vence' : `${plan.validity_days} días`}
                  </td>
                  <td className="py-2 pr-3">
                    <Badge tone={plan.active ? 'active' : 'inactive'}>
                      {plan.active ? 'Activo' : 'Inactivo'}
                    </Badge>
                  </td>
                  {canWrite ? (
                    <td className="whitespace-nowrap py-2 text-right">
                      <Button variant="ghost" onClick={() => startEdit(plan)}>
                        Editar
                      </Button>
                      <Button
                        variant="ghost"
                        disabled={save.isPending}
                        onClick={() => save.mutate({ id: plan.id, input: { active: !plan.active } })}
                      >
                        {plan.active ? 'Desactivar' : 'Reactivar'}
                      </Button>
                    </td>
                  ) : null}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </Dialog>
  );
}
