import { zodResolver } from '@hookform/resolvers/zod';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { Link, useLocation } from 'react-router-dom';
import { z } from 'zod';

import { ApiError } from '../../api/client';
import { publicAccountsApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { Button } from '../../components/ui/Button';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input } from '../../components/ui/Field';

const schema = z
  .object({
    new_password: z.string().min(12, 'Usa al menos 12 caracteres.'),
    confirm_password: z.string().min(1, 'Repite la nueva contraseña.'),
  })
  .refine((values) => values.new_password === values.confirm_password, {
    message: 'Las contraseñas no coinciden.',
    path: ['confirm_password'],
  });

type FormValues = z.infer<typeof schema>;

const linkClass = 'mt-6 inline-block text-sm font-medium text-brand hover:underline';

export function ResetPasswordPage() {
  const { status, logout } = useAuth();
  const { hash } = useLocation();
  const token = new URLSearchParams(hash.slice(1)).get('token') ?? '';
  const [done, setDone] = useState(false);
  const [linkError, setLinkError] = useState<string | null>(
    token ? null : 'El enlace está incompleto. Pide uno nuevo.',
  );
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({ resolver: zodResolver(schema) });

  const onSubmit = handleSubmit(async (values) => {
    try {
      await publicAccountsApi.confirmPasswordReset(token, values.new_password);
    } catch (error) {
      if (error instanceof ApiError && error.fields?.token) {
        setLinkError(error.message);
      } else {
        setError('root', {
          message: error instanceof ApiError ? error.message : 'No se pudo cambiar la contraseña.',
        });
      }
      return;
    }
    // El cambio cerró todas las sesiones: la guardada en este navegador ya no sirve.
    if (status !== 'anonymous') await logout();
    setDone(true);
  });

  return (
    <main className="mx-auto flex min-h-screen max-w-md items-center px-6">
      <section className="w-full rounded-lg border border-line bg-panel p-8">
        {done ? (
          <div role="status">
            <h1 className="text-xl font-semibold text-ink">Contraseña actualizada</h1>
            <p className="mt-2 text-sm text-muted">
              Ya puedes entrar con tu contraseña nueva. Cerramos las sesiones que tenías abiertas.
            </p>
            <Link to="/login" className={linkClass}>
              Iniciar sesión
            </Link>
          </div>
        ) : linkError ? (
          <>
            <h1 className="mb-4 text-xl font-semibold text-ink">No pudimos usar este enlace</h1>
            <ErrorBanner message={linkError} />
            <Link to="/recuperar" className={linkClass}>
              Pedir un enlace nuevo
            </Link>
          </>
        ) : (
          <>
            <h1 className="text-xl font-semibold text-ink">Elige una contraseña nueva</h1>
            <p className="mt-2 text-sm text-muted">Usa al menos 12 caracteres.</p>
            <form className="mt-6 space-y-4" onSubmit={onSubmit} noValidate>
              {errors.root?.message ? <ErrorBanner message={errors.root.message} /> : null}
              <Field
                label="Nueva contraseña"
                htmlFor="reset-new"
                error={errors.new_password?.message}
              >
                <Input
                  id="reset-new"
                  type="password"
                  autoComplete="new-password"
                  {...register('new_password')}
                />
              </Field>
              <Field
                label="Repetir contraseña"
                htmlFor="reset-confirm"
                error={errors.confirm_password?.message}
              >
                <Input
                  id="reset-confirm"
                  type="password"
                  autoComplete="new-password"
                  {...register('confirm_password')}
                />
              </Field>
              <Button type="submit" loading={isSubmitting} loadingLabel="Guardando…">
                Guardar contraseña
              </Button>
            </form>
          </>
        )}
      </section>
    </main>
  );
}
