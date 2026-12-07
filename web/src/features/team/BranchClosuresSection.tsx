import { zodResolver } from '@hookform/resolvers/zod';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { z } from 'zod';

import { ApiError } from '../../api/client';
import { teamApi } from '../../api/runtime';
import type { BranchClosureInput } from '../../api/team';
import { queryKeys } from '../../api/queryKeys';
import { useAuth } from '../../auth/AuthProvider';
import { Button } from '../../components/ui/Button';
import { ConfirmDialog, Dialog } from '../../components/ui/Dialog';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, FormRow, Input, Select } from '../../components/ui/Field';
import { Skeleton } from '../../components/ui/Skeleton';
import { dateTimeLocalToISO, formatDateTime, formatTime, shiftDate, todayInZone } from '../../lib/dates';

const schema = z.object({
  branch: z.string().min(1, 'Selecciona una sucursal.'),
  start_local: z.string().regex(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/, 'Indica el inicio.'),
  end_local: z.string().regex(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/, 'Indica el término.'),
  reason: z.string().trim().max(240, 'Máximo 240 caracteres.'),
}).refine((values) => values.end_local > values.start_local, {
  message: 'El término debe ser posterior al inicio.',
  path: ['end_local'],
});

type FormValues = z.infer<typeof schema>;

function BranchClosureDialog({ onClose, onSaved }: { onClose: () => void; onSaved: () => void }) {
  const { bootstrap } = useAuth();
  const branches = (bootstrap?.branches ?? []).filter((branch) => branch.active);
  const firstBranch = branches[0];
  const today = todayInZone(firstBranch?.timezone ?? 'America/Santiago');
  const { register, handleSubmit, watch, formState: { errors } } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      branch: firstBranch?.id ?? '',
      start_local: `${today}T00:00`,
      end_local: `${shiftDate(today, 1)}T00:00`,
      reason: '',
    },
  });
  const branchId = watch('branch');
  const timezone = branches.find((branch) => branch.id === branchId)?.timezone ?? 'America/Santiago';
  const mutation = useMutation({
    mutationFn: (values: FormValues): Promise<unknown> => {
      const payload: BranchClosureInput = {
        branch: values.branch,
        starts_at: dateTimeLocalToISO(values.start_local, timezone),
        ends_at: dateTimeLocalToISO(values.end_local, timezone),
        reason: values.reason,
      };
      return teamApi.branchClosures.create(payload);
    },
    onSuccess: () => {
      onSaved();
      onClose();
    },
  });

  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }} title="Nuevo cierre de sucursal"
      description="Bloquea reservas nuevas para un día festivo, cierre o tramo horario excepcional. Las reservas existentes se conservan.">
      <form onSubmit={handleSubmit((values) => mutation.mutate(values))} className="space-y-4" noValidate>
        {mutation.error ? <ErrorBanner message={mutation.error instanceof ApiError ? mutation.error.message : 'No se pudo guardar el cierre.'} /> : null}
        <Field label="Sucursal" htmlFor="closure-branch" error={errors.branch?.message} hint={`Las horas usan la zona ${timezone}. Para cerrar todo el día, usa medianoche a medianoche.`}>
          <Select id="closure-branch" {...register('branch')}>
            <option value="">Selecciona una sucursal</option>
            {branches.map((branch) => <option key={branch.id} value={branch.id}>{branch.name}</option>)}
          </Select>
        </Field>
        <FormRow>
          <Field label="Inicio" htmlFor="closure-start" error={errors.start_local?.message}>
            <Input id="closure-start" type="datetime-local" {...register('start_local')} />
          </Field>
          <Field label="Término" htmlFor="closure-end" error={errors.end_local?.message}>
            <Input id="closure-end" type="datetime-local" {...register('end_local')} />
          </Field>
        </FormRow>
        <Field label="Motivo" htmlFor="closure-reason" error={errors.reason?.message}>
          <Input id="closure-reason" placeholder="Feriado, mantención…" {...register('reason')} />
        </Field>
        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancelar</Button>
          <Button type="submit" loading={mutation.isPending} loadingLabel="Guardando…">Guardar cierre</Button>
        </div>
      </form>
    </Dialog>
  );
}

export function BranchClosuresSection() {
  const { company, bootstrap, can } = useAuth();
  const queryClient = useQueryClient();
  const [page, setPage] = useState(1);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [pendingDelete, setPendingDelete] = useState<{ id: string; label: string } | null>(null);
  const branches = (bootstrap?.branches ?? []).filter((branch) => branch.active);
  const queryKey = queryKeys.branchClosures(company?.id ?? '');
  const query = useQuery({
    queryKey: [...queryKey, page],
    queryFn: () => teamApi.branchClosures.list({ page }),
    enabled: Boolean(company),
  });
  const remove = useMutation({
    mutationFn: (id: string) => teamApi.branchClosures.remove(id),
    onSuccess: () => {
      setPendingDelete(null);
      void queryClient.invalidateQueries({ queryKey });
    },
  });
  const items = query.data?.results ?? [];
  const branchName = (id: string) => branches.find((branch) => branch.id === id)?.name ?? 'Sucursal';
  const timezoneFor = (id: string) => branches.find((branch) => branch.id === id)?.timezone ?? 'America/Santiago';

  return (
    <section>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-ink">Feriados y cierres</h2>
          <p className="text-sm text-muted">Excepciones que impiden tomar reservas en una sucursal.</p>
        </div>
        {can('workforce.write') && branches.length > 0 ? <Button onClick={() => setDialogOpen(true)}>Nuevo cierre</Button> : null}
      </div>
      {remove.error ? <ErrorBanner message={remove.error instanceof ApiError ? remove.error.message : 'No se pudo eliminar el cierre.'} /> : null}
      {query.isError ? <ErrorBanner message="No se pudieron cargar los cierres." onRetry={() => void query.refetch()} /> : null}
      {query.isPending ? <Skeleton rows={3} /> : null}
      {branches.length === 0 && !query.isPending ? <EmptyState title="Sin sucursales activas" description="Activa una sucursal para configurar sus cierres." /> : null}
      {query.isSuccess && items.length === 0 ? <EmptyState title="Sin cierres registrados" description="Los feriados y horarios excepcionales que agregues aparecerán aquí." /> : null}
      {items.length > 0 ? (
        <>
          <ul className="divide-y divide-line rounded-lg border border-line bg-panel">
            {items.map((item) => {
              const timezone = timezoneFor(item.branch);
              return (
                <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 p-4 text-sm">
                  <div>
                    <p className="font-medium text-ink">{branchName(item.branch)} · {formatDateTime(item.starts_at, timezone)} – {formatTime(item.ends_at, timezone)}</p>
                    <p className="text-xs text-muted">{item.reason || 'Cierre excepcional'}</p>
                  </div>
                  {can('workforce.write') ? <Button variant="ghost" aria-label={`Eliminar cierre ${item.reason || 'sin motivo'}`} onClick={() => setPendingDelete({ id: item.id, label: `${branchName(item.branch)} · ${formatDateTime(item.starts_at, timezone)}` })}>Eliminar</Button> : null}
                </li>
              );
            })}
          </ul>
          <div className="mt-3 flex justify-between">
            <Button variant="secondary" disabled={!query.data?.previous} onClick={() => setPage((current) => Math.max(1, current - 1))}>Más recientes</Button>
            <Button variant="secondary" disabled={!query.data?.next} onClick={() => setPage((current) => current + 1)}>Anteriores</Button>
          </div>
        </>
      ) : null}
      {dialogOpen ? <BranchClosureDialog onClose={() => setDialogOpen(false)} onSaved={() => { setPage(1); void queryClient.invalidateQueries({ queryKey }); }} /> : null}
      <ConfirmDialog open={Boolean(pendingDelete)} onOpenChange={(open) => { if (!open) setPendingDelete(null); }} title="Eliminar cierre" description={pendingDelete ? `Se eliminará el cierre ${pendingDelete.label}. La sucursal podrá volver a recibir reservas en ese período.` : ''} confirmLabel="Eliminar" loading={remove.isPending} onConfirm={() => { if (pendingDelete) remove.mutate(pendingDelete.id); }} />
    </section>
  );
}
