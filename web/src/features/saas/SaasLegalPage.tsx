import { zodResolver } from '@hookform/resolvers/zod';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { Link } from 'react-router-dom';
import { z } from 'zod';

import { ApiError } from '../../api/client';
import { queryKeys } from '../../api/queryKeys';
import { saasApi } from '../../api/runtime';
import { Button } from '../../components/ui/Button';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, FormRow, Input } from '../../components/ui/Field';
import { PageHeader } from '../../components/ui/PageHeader';
import { Skeleton } from '../../components/ui/Skeleton';

const DOCS = [
  { slug: 'terminos', label: 'Términos de uso' },
  { slug: 'privacidad', label: 'Política de privacidad' },
  { slug: 'cookies', label: 'Política de cookies' },
  { slug: 'reembolsos', label: 'Política de reembolsos' },
];

const schema = z.object({
  legal_name: z.string().min(1, 'Indica la razón social.'),
  tax_id: z.string().max(20, 'Usa hasta 20 caracteres.'),
  address: z.string().max(240, 'Usa hasta 240 caracteres.'),
  contact_email: z
    .string()
    .max(254)
    .refine(
      (value) => !value || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value),
      'Ingresa un correo válido.',
    ),
  phone: z.string().max(32, 'Usa hasta 32 caracteres.'),
});

type FormValues = z.infer<typeof schema>;

function formatSavedAt(value: string | null) {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  return date.toLocaleString('es-CL', { dateStyle: 'medium', timeStyle: 'short' });
}

export function SaasLegalPage() {
  const queryClient = useQueryClient();
  const [saved, setSaved] = useState(false);
  const legalQuery = useQuery({
    queryKey: queryKeys.saasLegal(),
    queryFn: () => saasApi.getLegal(),
  });
  const {
    register, handleSubmit, reset,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    values: legalQuery.data,
  });
  const mutation = useMutation({
    mutationFn: (values: FormValues) => saasApi.updateLegal(values),
    onSuccess: (profile) => {
      queryClient.setQueryData(queryKeys.saasLegal(), profile);
      setSaved(true);
      reset(profile);
    },
  });

  if (legalQuery.error) {
    return (
      <section>
        <PageHeader title="Datos legales" />
        <ErrorBanner
          message="No se pudieron cargar los datos legales."
          onRetry={() => void legalQuery.refetch()}
        />
      </section>
    );
  }

  if (legalQuery.isPending) {
    return (
      <section>
        <PageHeader title="Datos legales" />
        <Skeleton rows={4} />
      </section>
    );
  }

  const profile = legalQuery.data;
  const pendingContact = !profile.tax_id.trim() || !profile.contact_email.trim();
  const savedAt = formatSavedAt(profile.updated_at);
  const submitError =
    mutation.error instanceof ApiError
      ? mutation.error.message
      : mutation.error
        ? 'No se pudieron guardar los datos. Intenta nuevamente.'
        : null;

  return (
    <section className="space-y-6">
      <PageHeader
        title="Datos legales del responsable"
        description="Estos datos se publican en los términos, la política de privacidad y las demás páginas legales."
      />

      {pendingContact ? (
        <div className="rounded-control border border-warning bg-warning-soft p-4 text-sm text-warning">
          Información de contacto pendiente: completa RUT y correo para publicar los documentos.
        </div>
      ) : null}

      <form
        className="space-y-5 rounded-card border border-line bg-panel p-6"
        onSubmit={handleSubmit((values) => {
          setSaved(false);
          mutation.mutate(values);
        })}
        noValidate
      >
        {submitError ? <ErrorBanner message={submitError} /> : null}
        <FormRow>
          <Field label="Razón social" htmlFor="legal-name" error={errors.legal_name?.message}>
            <Input id="legal-name" {...register('legal_name')} />
          </Field>
          <Field label="RUT" htmlFor="legal-tax-id" error={errors.tax_id?.message}>
            <Input id="legal-tax-id" {...register('tax_id')} />
          </Field>
        </FormRow>
        <Field label="Dirección" htmlFor="legal-address" error={errors.address?.message}>
          <Input id="legal-address" {...register('address')} />
        </Field>
        <FormRow>
          <Field label="Correo de contacto" htmlFor="legal-email" error={errors.contact_email?.message}>
            <Input id="legal-email" type="email" {...register('contact_email')} />
          </Field>
          <Field label="Teléfono" htmlFor="legal-phone" error={errors.phone?.message}>
            <Input id="legal-phone" {...register('phone')} />
          </Field>
        </FormRow>
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" loading={isSubmitting || mutation.isPending} loadingLabel="Guardando…">
            Guardar cambios
          </Button>
          {saved ? (
            <p className="text-sm font-semibold text-success">
              Guardado{savedAt ? ` · ${savedAt}` : ''}
            </p>
          ) : null}
        </div>
      </form>

      <div className="rounded-card border border-line bg-panel p-6">
        <h2 className="text-lg font-extrabold tracking-tight text-ink">Documentos publicados</h2>
        <p className="mt-1 text-sm text-muted">
          Vista previa de lo que ven tus clientes en el sitio público.
        </p>
        <ul className="mt-4 divide-y divide-line text-sm">
          {DOCS.map((doc) => (
            <li key={doc.slug} className="flex flex-wrap items-center justify-between gap-2 py-3">
              <span className="font-semibold text-ink">{doc.label}</span>
              <Link
                to={`/legal/${doc.slug}`}
                target="_blank"
                rel="noreferrer noopener"
                className="font-semibold text-brand hover:underline"
              >
                Ver página
              </Link>
            </li>
          ))}
        </ul>
        {savedAt ? (
          <p className="mt-4 text-xs text-muted">Última actualización: {savedAt}</p>
        ) : null}
      </div>
    </section>
  );
}
