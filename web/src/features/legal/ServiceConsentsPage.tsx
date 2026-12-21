import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { ApiError } from '../../api/client';
import type { ServiceConsentTemplate } from '../../api/consents';
import { consentsApi, servicesApi } from '../../api/runtime';
import { queryKeys } from '../../api/queryKeys';
import { useAuth } from '../../auth/AuthProvider';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input, Select, Textarea } from '../../components/ui/Field';
import { PageHeader } from '../../components/ui/PageHeader';
import { Skeleton } from '../../components/ui/Skeleton';

export function ServiceConsentsPage() {
  const { company, can } = useAuth();
  const companyId = company?.id ?? '';
  const canWrite = can('legal.manage');
  const queryClient = useQueryClient();
  const [service, setService] = useState('');
  const [editing, setEditing] = useState<ServiceConsentTemplate | null>(null);
  const [name, setName] = useState('');
  const [version, setVersion] = useState('');
  const [content, setContent] = useState('');
  const [error, setError] = useState('');
  const services = useQuery({
    queryKey: queryKeys.services(companyId, { active: true }),
    queryFn: () => servicesApi.list({ active: true }),
    enabled: Boolean(company),
  });
  const templates = useQuery({
    queryKey: ['service-consent-templates', companyId, service],
    queryFn: () => consentsApi.templates(service || undefined),
    enabled: Boolean(company),
  });
  const acceptances = useQuery({
    queryKey: ['service-consent-acceptances', companyId],
    queryFn: () => consentsApi.acceptances(),
    enabled: Boolean(company),
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ['service-consent-templates', companyId] });
    void queryClient.invalidateQueries({ queryKey: ['service-consent-acceptances', companyId] });
  };
  const save = useMutation({
    mutationFn: () => {
      const input = {
        service,
        name: name.trim(),
        version: version.trim(),
        content: content.trim(),
        active: editing?.active ?? true,
      };
      return editing
        ? consentsApi.updateTemplate(editing.id, input)
        : consentsApi.createTemplate(input);
    },
    onSuccess: () => {
      setEditing(null);
      setName('');
      setVersion('');
      setContent('');
      setError('');
      refresh();
    },
    onError: (cause: Error) => setError(cause.message),
  });
  const toggle = useMutation({
    mutationFn: (template: ServiceConsentTemplate) =>
      consentsApi.updateTemplate(template.id, { active: !template.active }),
    onSuccess: refresh,
    onError: (cause: Error) => setError(cause.message),
  });

  const templateRows = templates.data?.results ?? [];
  const acceptanceRows = acceptances.data?.results ?? [];
  const loadingError = templates.error ?? acceptances.error;
  const message =
    loadingError instanceof ApiError
      ? loadingError.message
      : loadingError
        ? 'No se pudieron cargar los consentimientos.'
        : error;

  function edit(template: ServiceConsentTemplate) {
    setEditing(template);
    setService(template.service);
    setName(template.name);
    setVersion(template.version);
    setContent(template.content);
  }

  return (
    <section>
      <PageHeader
        title="Consentimientos"
        description="Gestiona documentos versionados por servicio y revisa las aceptaciones registradas por los clientes."
      />
      {message ? <ErrorBanner message={message} /> : null}
      <div className="mb-5 max-w-sm">
        <Field label="Filtrar por servicio" htmlFor="consents-service-filter">
          <Select id="consents-service-filter" value={service} onChange={(event) => setService(event.target.value)}>
            <option value="">Todos los servicios</option>
            {(services.data?.results ?? []).map((item) => (
              <option key={item.id} value={item.id}>{item.name}</option>
            ))}
          </Select>
        </Field>
      </div>

      {canWrite ? (
        <form
          className="mb-6 rounded-card border border-line bg-panel p-4"
          onSubmit={(event) => {
            event.preventDefault();
            save.mutate();
          }}
        >
          <h2 className="mb-3 text-base font-semibold text-ink">
            {editing ? 'Editar documento' : 'Crear documento versionado'}
          </h2>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Servicio" htmlFor="consent-service">
              <Select required id="consent-service" value={service} onChange={(event) => setService(event.target.value)}>
                <option value="">Selecciona un servicio</option>
                {(services.data?.results ?? []).map((item) => (
                  <option key={item.id} value={item.id}>{item.name}</option>
                ))}
              </Select>
            </Field>
            <Field label="Nombre" htmlFor="consent-name">
              <Input id="consent-name" required maxLength={120} value={name} onChange={(event) => setName(event.target.value)} />
            </Field>
            <Field label="Versión" htmlFor="consent-version">
              <Input id="consent-version" required maxLength={32} placeholder="1.0" value={version} onChange={(event) => setVersion(event.target.value)} />
            </Field>
          </div>
          <Field label="Texto del consentimiento" htmlFor="consent-content" className="mt-3">
            <Textarea id="consent-content" required minLength={10} rows={5} value={content} onChange={(event) => setContent(event.target.value)} />
          </Field>
          <div className="mt-3 flex gap-2">
            <Button type="submit" loading={save.isPending}>{editing ? 'Guardar cambios' : 'Crear consentimiento'}</Button>
            {editing ? (
              <Button type="button" variant="secondary" onClick={() => {
                setEditing(null); setName(''); setVersion(''); setContent('');
              }}>Cancelar edición</Button>
            ) : null}
          </div>
        </form>
      ) : null}

      <h2 className="mb-2 text-lg font-semibold text-ink">Documentos</h2>
      {templates.isPending ? <Skeleton rows={3} /> : null}
      {templateRows.length === 0 && templates.isSuccess ? (
        <EmptyState title="Sin documentos" description="No hay consentimientos configurados para este filtro." />
      ) : null}
      {templateRows.length > 0 ? (
        <div className="mb-7 overflow-x-auto rounded-card border border-line bg-panel">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-line text-xs uppercase text-muted">
              <tr><th className="px-4 py-3">Nombre</th><th className="px-4 py-3">Servicio</th><th className="px-4 py-3">Versión</th><th className="px-4 py-3">Estado</th>{canWrite ? <th className="px-4 py-3">Acciones</th> : null}</tr>
            </thead>
            <tbody className="divide-y divide-line">
              {templateRows.map((template) => (
                <tr key={template.id}>
                  <td className="px-4 py-3">{template.name}</td>
                  <td className="px-4 py-3">{services.data?.results.find((item) => item.id === template.service)?.name ?? 'Servicio'}</td>
                  <td className="px-4 py-3">{template.version}</td>
                  <td className="px-4 py-3"><Badge tone={template.active ? 'active' : 'inactive'}>{template.active ? 'Activo' : 'Inactivo'}</Badge></td>
                  {canWrite ? (
                    <td className="px-4 py-3">
                      <Button variant="ghost" onClick={() => edit(template)}>Editar</Button>
                      <Button variant="ghost" onClick={() => toggle.mutate(template)}>{template.active ? 'Desactivar' : 'Activar'}</Button>
                    </td>
                  ) : null}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      <h2 className="mb-2 text-lg font-semibold text-ink">Aceptaciones registradas</h2>
      {acceptances.isPending ? <Skeleton rows={3} /> : null}
      {acceptanceRows.length === 0 && acceptances.isSuccess ? (
        <EmptyState title="Sin aceptaciones" description="Cuando un cliente acepte desde el enlace de su reserva, el registro aparecerá aquí." />
      ) : null}
      {acceptanceRows.length > 0 ? (
        <div className="overflow-x-auto rounded-card border border-line bg-panel">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-line text-xs uppercase text-muted">
              <tr><th className="px-4 py-3">Fecha</th><th className="px-4 py-3">Cliente</th><th className="px-4 py-3">Servicio</th><th className="px-4 py-3">Versión</th><th className="px-4 py-3">Documento aceptado</th></tr>
            </thead>
            <tbody className="divide-y divide-line">
              {acceptanceRows.map((acceptance) => (
                <tr key={acceptance.id}>
                  <td className="px-4 py-3">{new Date(acceptance.accepted_at).toLocaleString('es-CL')}</td>
                  <td className="px-4 py-3">{acceptance.customer_name}</td>
                  <td className="px-4 py-3">{acceptance.service_name}</td>
                  <td className="px-4 py-3">{acceptance.version}</td>
                  <td className="px-4 py-3">
                    <details>
                      <summary className="cursor-pointer text-brand">Ver versión registrada</summary>
                      <p className="mt-2 max-w-xl whitespace-pre-wrap text-xs text-muted">{acceptance.content_snapshot}</p>
                    </details>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </section>
  );
}
