import { zodResolver } from '@hookform/resolvers/zod';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { Link } from 'react-router-dom';
import { z } from 'zod';

import { ApiError } from '../../api/client';
import { publicAccountsApi } from '../../api/runtime';
import { Button } from '../../components/ui/Button';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input } from '../../components/ui/Field';

const schema = z.object({
  email: z.string().trim().min(1, 'Ingresa tu correo.').email('Ingresa un correo válido.'),
});

type FormValues = z.infer<typeof schema>;

export function ForgotPasswordPage() {
  const [sentTo, setSentTo] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({ resolver: zodResolver(schema), defaultValues: { email: '' } });

  const onSubmit = handleSubmit(async ({ email }) => {
    try {
      await publicAccountsApi.requestPasswordReset(email);
      setSentTo(email);
    } catch (error) {
      setError('root', {
        message: error instanceof ApiError ? error.message : 'No se pudo enviar el correo.',
      });
    }
  });

  return (
    <main className="mx-auto flex min-h-screen max-w-md items-center px-6">
      <section className="w-full rounded-lg border border-line bg-panel p-8">
        {sentTo ? (
          <div role="status">
            <h1 className="text-xl font-semibold text-ink">Revisa tu correo</h1>
            <p className="mt-2 text-sm text-muted">
              Si <strong className="break-all text-ink">{sentTo}</strong> tiene una cuenta, te
              enviamos un enlace para elegir una contraseña nueva. Vence en una hora.
            </p>
            <p className="mt-2 text-sm text-muted">Si no lo ves, busca en la carpeta de spam.</p>
          </div>
        ) : (
          <>
            <h1 className="text-xl font-semibold text-ink">Recuperar contraseña</h1>
            <p className="mt-2 text-sm text-muted">
              Escribe el correo de tu cuenta y te enviaremos un enlace para elegir una nueva.
            </p>
            <form className="mt-6 space-y-4" onSubmit={onSubmit} noValidate>
              {errors.root?.message ? <ErrorBanner message={errors.root.message} /> : null}
              <Field label="Correo" htmlFor="forgot-email" error={errors.email?.message}>
                <Input id="forgot-email" type="email" autoComplete="email" {...register('email')} />
              </Field>
              <Button type="submit" loading={isSubmitting} loadingLabel="Enviando…">
                Enviar enlace
              </Button>
            </form>
          </>
        )}
        <Link
          to="/login"
          className="mt-6 inline-block text-sm font-medium text-brand hover:underline"
        >
          ← Volver a iniciar sesión
        </Link>
      </section>
    </main>
  );
}
