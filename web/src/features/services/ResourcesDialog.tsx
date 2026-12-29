import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { ApiError } from '../../api/client';
import { queryKeys } from '../../api/queryKeys';
import type { Resource, ResourceInput } from '../../api/resources';
import { resourcesApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Dialog } from '../../components/ui/Dialog';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input, Select } from '../../components/ui/Field';
import { Skeleton } from '../../components/ui/Skeleton';

function messageOf(error: unknown): string {
  return error instanceof ApiError ? error.message : 'No se pudo guardar el recurso.';
}

export function ResourcesDialog({
  open,
  canWrite,
  onOpenChange,
}: {
  open: boolean;
  canWrite: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const { company, bootstrap } = useAuth();
  const queryClient = useQueryClient();
  const branches = (bootstrap?.branches ?? []).filter((branch) => branch.active);
  const [editing, setEditing] = useState<Resource | null>(null);
  const [name, setName] = useState('');
  const [branchId, setBranchId] = useState(branches[0]?.id ?? '');
  const [quantity, setQuantity] = useState('1');
  const [formError, setFormError] = useState('');

  const query = useQuery({
    queryKey: queryKeys.resources(company?.id ?? ''),
    queryFn: () => resourcesApi.listAll(),
    enabled: open && Boolean(company),
  });
  const resources = query.data ?? [];

  function resetForm() {
    setEditing(null);
    setName('');
    setQuantity('1');
    setFormError('');
  }

  const save = useMutation({
    mutationFn: ({ id, input }: { id?: string; input: Partial<ResourceInput> }) =>
      id ? resourcesApi.update(id, input) : resourcesApi.create(input as ResourceInput),
    onSuccess: () => {
      resetForm();
      void queryClient.invalidateQueries({ queryKey: queryKeys.resources(company?.id ?? '') });
      void queryClient.invalidateQueries({ queryKey: ['availability', company?.id] });
    },
    onError: (error) => setFormError(messageOf(error)),
  });

  function startEdit(resource: Resource) {
    setEditing(resource);
    setName(resource.name);
    setBranchId(resource.branch);
    setQuantity(String(resource.quantity));
    setFormError('');
  }

  function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const units = Number(quantity);
    if (!name.trim() || !branchId) {
      setFormError('Ingresa el nombre y la sucursal.');
      return;
    }
    if (quantity.trim() === '' || !Number.isInteger(units) || units < 0 || units > 100) {
      setFormError('La cantidad debe ser un número entero entre 0 y 100.');
      return;
    }
    setFormError('');
    save.mutate({
      id: editing?.id,
      input: {
        branch: branchId,
        name: name.trim(),
        quantity: units,
        ...(editing ? {} : { active: true }),
      },
    });
  }

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="Recursos"
      description="Cabinas, máquinas o equipos que se comparten. La agenda no permite usar más unidades de las que tienes a la misma hora."
      wide
    >
      {canWrite ? (
        <form
          className="mb-4 grid gap-3 rounded-lg border border-line p-4 sm:grid-cols-[1fr_1fr_8rem]"
          onSubmit={submit}
          noValidate
        >
          <Field label="Nombre del recurso" htmlFor="resource-name">
            <Input
              id="resource-name"
              maxLength={120}
              placeholder="Cabina, láser, camilla…"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </Field>
          <Field label="Sucursal del recurso" htmlFor="resource-branch">
            <Select
              id="resource-branch"
              value={branchId}
              onChange={(event) => setBranchId(event.target.value)}
            >
              {editing && !branches.some((branch) => branch.id === editing.branch) ? (
                <option value={editing.branch}>{editing.branch_name}</option>
              ) : null}
              {branches.map((branch) => (
                <option key={branch.id} value={branch.id}>
                  {branch.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Cantidad" htmlFor="resource-quantity">
            <Input
              id="resource-quantity"
              type="number"
              min={0}
              max={100}
              value={quantity}
              onChange={(event) => setQuantity(event.target.value)}
            />
          </Field>
          <p className="text-xs text-muted sm:col-span-3">
            Usa cantidad 0 si está en reparación: los servicios que lo necesitan dejarán de ofrecer
            horas. Las citas ya agendadas no cambian.
          </p>
          {formError ? (
            <div className="sm:col-span-3">
              <ErrorBanner message={formError} />
            </div>
          ) : null}
          <div className="flex gap-2 sm:col-span-3">
            <Button type="submit" loading={save.isPending} loadingLabel="Guardando…">
              {editing ? 'Guardar cambios' : 'Agregar recurso'}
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
          message="No se pudieron cargar los recursos."
          onRetry={() => void query.refetch()}
        />
      ) : null}
      {query.isPending ? <Skeleton rows={3} /> : null}
      {query.isSuccess && resources.length === 0 ? (
        <p className="py-5 text-center text-sm text-muted">Todavía no hay recursos.</p>
      ) : null}

      {resources.length > 0 ? (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-line text-xs uppercase tracking-wide text-muted">
              <tr>
                <th scope="col" className="py-2 pr-3">Recurso</th>
                <th scope="col" className="py-2 pr-3">Sucursal</th>
                <th scope="col" className="py-2 pr-3">Cantidad</th>
                <th scope="col" className="py-2 pr-3">Estado</th>
                {canWrite ? <th scope="col" className="py-2 text-right">Acciones</th> : null}
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {resources.map((resource) => (
                <tr key={resource.id}>
                  <td className="py-2 pr-3 font-medium text-ink">{resource.name}</td>
                  <td className="py-2 pr-3 text-muted">{resource.branch_name}</td>
                  <td className="py-2 pr-3 text-muted">
                    {resource.quantity === 0 ? '0 (fuera de servicio)' : resource.quantity}
                  </td>
                  <td className="py-2 pr-3">
                    <Badge tone={resource.active ? 'active' : 'inactive'}>
                      {resource.active ? 'Activo' : 'Inactivo'}
                    </Badge>
                  </td>
                  {canWrite ? (
                    <td className="py-2 text-right">
                      <Button variant="ghost" onClick={() => startEdit(resource)}>
                        Editar
                      </Button>
                      <Button
                        variant="ghost"
                        disabled={save.isPending}
                        onClick={() =>
                          save.mutate({ id: resource.id, input: { active: !resource.active } })
                        }
                      >
                        {resource.active ? 'Desactivar' : 'Reactivar'}
                      </Button>
                    </td>
                  ) : null}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-3 text-xs text-muted">
            Un recurso inactivo deja de limitar la agenda.
          </p>
        </div>
      ) : null}
    </Dialog>
  );
}
