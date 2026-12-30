import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { ApiError } from '../../api/client';
import type { BookingCommission, CommissionRate } from '../../api/sales';
import { salesApi, servicesApi, teamApi } from '../../api/runtime';
import { queryKeys } from '../../api/queryKeys';
import { useAuth } from '../../auth/AuthProvider';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Dialog } from '../../components/ui/Dialog';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input, Select } from '../../components/ui/Field';
import { PageHeader } from '../../components/ui/PageHeader';
import { Skeleton } from '../../components/ui/Skeleton';
import { formatMoney } from '../../lib/format';
import { TipsSummary } from './TipsSummary';

export function CommissionsPage() {
  const { company, can, bootstrap } = useAuth();
  const companyId = company?.id ?? '';
  const canWrite = can('commissions.manage');
  const queryClient = useQueryClient();
  const [worker, setWorker] = useState('');
  const [service, setService] = useState('');
  const [percentage, setPercentage] = useState('');
  const [editing, setEditing] = useState<CommissionRate | null>(null);
  const [reversing, setReversing] = useState<BookingCommission | null>(null);
  const [error, setError] = useState('');

  const ratesQuery = useQuery({
    queryKey: ['commission-rates', companyId],
    queryFn: () => salesApi.listCommissionRates(),
    enabled: Boolean(company),
  });
  const commissionsQuery = useQuery({
    queryKey: ['commissions', companyId],
    queryFn: () => salesApi.listCommissions(),
    enabled: Boolean(company),
  });
  const workersQuery = useQuery({
    queryKey: queryKeys.workers(companyId, { active: true }),
    queryFn: () => teamApi.workers.list({ page: 1 }),
    enabled: Boolean(company && canWrite),
  });
  const servicesQuery = useQuery({
    queryKey: queryKeys.services(companyId, { active: true }),
    queryFn: () => servicesApi.list({ active: true }),
    enabled: Boolean(company && canWrite),
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ['commission-rates', companyId] });
    void queryClient.invalidateQueries({ queryKey: ['commissions', companyId] });
  };
  const saveRate = useMutation({
    mutationFn: () =>
      editing
        ? salesApi.updateCommissionRate(editing.id, {
            worker, service, percentage, active: editing.active,
          })
        : salesApi.createCommissionRate({ worker, service, percentage }),
    onSuccess: () => {
      setWorker('');
      setService('');
      setPercentage('');
      setEditing(null);
      setError('');
      refresh();
    },
    onError: (cause: Error) => setError(cause.message),
  });
  const toggleRate = useMutation({
    mutationFn: (rate: CommissionRate) =>
      salesApi.updateCommissionRate(rate.id, { active: !rate.active }),
    onSuccess: refresh,
    onError: (cause: Error) => setError(cause.message),
  });

  const rates = ratesQuery.data?.results ?? [];
  const commissions = commissionsQuery.data?.results ?? [];
  const totalEarned = commissions.reduce(
    (total, item) => total + Number(item.amount) - Number(item.reversed_amount), 0,
  );
  const loadError = ratesQuery.error ?? commissionsQuery.error;
  const errorMessage =
    loadError instanceof ApiError
      ? loadError.message
      : loadError
        ? 'No se pudieron cargar las comisiones.'
        : error;

  return (
    <section>
      <PageHeader
        title="Comisiones"
        description="Comisiones porcentuales al completar una reserva. Los valores quedan registrados por sucursal y trabajador."
      />
      {errorMessage ? <ErrorBanner message={errorMessage} /> : null}
      <div className="mb-5 grid gap-3 sm:grid-cols-3">
        <div className="rounded-card border border-line bg-panel p-4">
          <p className="text-xs font-bold uppercase tracking-wide text-muted">Comisión neta acumulada</p>
          <p className="mt-2 text-2xl font-bold text-ink">{formatMoney(String(totalEarned))}</p>
        </div>
        <div className="rounded-card border border-line bg-panel p-4">
          <p className="text-xs font-bold uppercase tracking-wide text-muted">Reglas activas</p>
          <p className="mt-2 text-2xl font-bold text-ink">{rates.filter((rate) => rate.active).length}</p>
        </div>
        <div className="rounded-card border border-line bg-panel p-4">
          <p className="text-xs font-bold uppercase tracking-wide text-muted">Personal</p>
          <p className="mt-2 text-2xl font-bold text-ink">{bootstrap?.membership.role_display ?? 'Empresa'}</p>
        </div>
      </div>

      {can('commissions.read') ? <TipsSummary key={companyId} /> : null}

      {canWrite ? (
        <form
          className="mb-6 rounded-card border border-line bg-panel p-4"
          onSubmit={(event) => {
            event.preventDefault();
            saveRate.mutate();
          }}
        >
          <h2 className="mb-3 text-base font-semibold text-ink">
            {editing ? 'Editar regla de comisión' : 'Configurar comisión'}
          </h2>
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Trabajador" htmlFor="commission-worker">
              <Select required value={worker} id="commission-worker" onChange={(event) => setWorker(event.target.value)}>
                <option value="">Selecciona un trabajador</option>
                {(workersQuery.data?.results ?? []).map((item) => (
                  <option key={item.id} value={item.id}>{item.display_name}</option>
                ))}
              </Select>
            </Field>
            <Field label="Servicio" htmlFor="commission-service">
              <Select required value={service} id="commission-service" onChange={(event) => setService(event.target.value)}>
                <option value="">Selecciona un servicio</option>
                {(servicesQuery.data?.results ?? []).map((item) => (
                  <option key={item.id} value={item.id}>{item.name}</option>
                ))}
              </Select>
            </Field>
            <Field label="Porcentaje" htmlFor="commission-percentage">
              <Input
                id="commission-percentage"
                type="number"
                min="0"
                max="100"
                step="0.01"
                required
                value={percentage}
                onChange={(event) => setPercentage(event.target.value)}
              />
            </Field>
          </div>
          <div className="mt-3 flex gap-2">
            <Button type="submit" loading={saveRate.isPending}>
              {editing ? 'Guardar cambios' : 'Agregar regla'}
            </Button>
            {editing ? (
              <Button
                type="button"
                variant="secondary"
                onClick={() => { setEditing(null); setWorker(''); setService(''); setPercentage(''); }}
              >
                Cancelar edición
              </Button>
            ) : null}
          </div>
        </form>
      ) : null}

      <h2 className="mb-2 text-lg font-semibold text-ink">Reglas por trabajador y servicio</h2>
      {ratesQuery.isPending ? <Skeleton rows={3} /> : null}
      {rates.length === 0 && ratesQuery.isSuccess ? (
        <EmptyState title="Sin reglas" description="Configura un porcentaje; se aplicará cuando el servicio se marque como completado." />
      ) : null}
      {rates.length > 0 ? (
        <div className="mb-7 overflow-x-auto rounded-card border border-line bg-panel">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-line text-xs uppercase text-muted">
              <tr><th className="px-4 py-3">Trabajador</th><th className="px-4 py-3">Servicio</th><th className="px-4 py-3">Comisión</th><th className="px-4 py-3">Estado</th>{canWrite ? <th className="px-4 py-3">Acciones</th> : null}</tr>
            </thead>
            <tbody className="divide-y divide-line">
              {rates.map((rate) => (
                <tr key={rate.id}>
                  <td className="px-4 py-3">{rate.worker_name}</td>
                  <td className="px-4 py-3">{rate.service_name}</td>
                  <td className="px-4 py-3">{rate.percentage}%</td>
                  <td className="px-4 py-3"><Badge tone={rate.active ? 'active' : 'inactive'}>{rate.active ? 'Activa' : 'Inactiva'}</Badge></td>
                  {canWrite ? (
                    <td className="px-4 py-3">
                      <Button variant="ghost" onClick={() => {
                        setEditing(rate); setWorker(rate.worker); setService(rate.service); setPercentage(rate.percentage);
                      }}>Editar</Button>
                      <Button variant="ghost" onClick={() => toggleRate.mutate(rate)}>
                        {rate.active ? 'Desactivar' : 'Activar'}
                      </Button>
                    </td>
                  ) : null}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      <h2 className="mb-2 text-lg font-semibold text-ink">Comisiones acumuladas</h2>
      {commissionsQuery.isPending ? <Skeleton rows={3} /> : null}
      {commissions.length === 0 && commissionsQuery.isSuccess ? (
        <EmptyState title="Sin comisiones acumuladas" description="Las comisiones aparecerán aquí al completar reservas con una regla activa." />
      ) : null}
      {commissions.length > 0 ? (
        <div className="overflow-x-auto rounded-card border border-line bg-panel">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-line text-xs uppercase text-muted">
              <tr><th className="px-4 py-3">Fecha</th><th className="px-4 py-3">Trabajador</th><th className="px-4 py-3">Servicio / reserva</th><th className="px-4 py-3">Sucursal</th><th className="px-4 py-3">Regla</th><th className="px-4 py-3 text-right">Neto</th>{canWrite ? <th className="px-4 py-3">Acciones</th> : null}</tr>
            </thead>
            <tbody className="divide-y divide-line">
              {commissions.map((item) => {
                const net = Number(item.amount) - Number(item.reversed_amount);
                return (
                  <tr key={item.id}>
                    <td className="px-4 py-3">{new Date(item.accrued_at).toLocaleDateString('es-CL')}</td>
                    <td className="px-4 py-3">{item.worker_name}</td>
                    <td className="px-4 py-3">{item.service_name} · {item.booking_code}</td>
                    <td className="px-4 py-3">{item.branch_name}</td>
                    <td className="px-4 py-3">{item.percentage}% de {formatMoney(item.base_amount)}</td>
                    <td className="px-4 py-3 text-right">{formatMoney(String(net))}</td>
                    {canWrite ? <td className="px-4 py-3"><Button variant="ghost" disabled={net <= 0} onClick={() => setReversing(item)}>Registrar reverso</Button></td> : null}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : null}
      <ReversalDialog
        commission={reversing}
        onClose={() => setReversing(null)}
        onDone={() => { setReversing(null); refresh(); }}
      />
    </section>
  );
}

function ReversalDialog({
  commission,
  onClose,
  onDone,
}: {
  commission: BookingCommission | null;
  onClose: () => void;
  onDone: () => void;
}) {
  const [reason, setReason] = useState('');
  const [amount, setAmount] = useState('');
  const [error, setError] = useState('');
  const queryClient = useQueryClient();
  const mutation = useMutation({
    mutationFn: () => salesApi.reverseCommission(commission!.id, reason.trim(), amount || undefined),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['commissions'] });
      setReason('');
      setAmount('');
      setError('');
      onDone();
    },
    onError: (cause: Error) => setError(cause.message),
  });
  return (
    <Dialog
      open={Boolean(commission)}
      onOpenChange={(open) => { if (!open) onClose(); }}
      title="Reversar comisión"
      description={commission ? `${commission.worker_name} · ${commission.booking_code} · máximo ${formatMoney(String(Number(commission.amount) - Number(commission.reversed_amount)))}.` : ''}
      footer={<><Button variant="secondary" onClick={onClose}>Cancelar</Button><Button loading={mutation.isPending} onClick={() => mutation.mutate()}>Registrar reverso</Button></>}
    >
      {error ? <ErrorBanner message={error} /> : null}
      <div className="space-y-3">
        <Field label="Motivo (obligatorio)" htmlFor="commission-reversal-reason">
          <Input id="commission-reversal-reason" required value={reason} onChange={(event) => setReason(event.target.value)} />
        </Field>
        <Field label="Monto (vacío = saldo completo)" htmlFor="commission-reversal-amount">
          <Input id="commission-reversal-amount" type="number" min="0.01" step="0.01" value={amount} onChange={(event) => setAmount(event.target.value)} />
        </Field>
      </div>
    </Dialog>
  );
}
