import { zodResolver } from '@hookform/resolvers/zod';
import { useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { z } from 'zod';

import { ApiError } from '../../api/client';
import { useAuth } from '../../auth/AuthProvider';
import { Button } from '../../components/ui/Button';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input } from '../../components/ui/Field';
import { firstAllowedPath } from '../../lib/permissions';
import { LoginBrandPanel } from '../public/LoginBrandPanel';
import { PublicFooter } from '../public/PublicFooter';

const schema = z.object({
  email: z.string().min(1, 'Ingresa tu correo.').email('Ingresa un correo válido.'),
  password: z.string().min(1, 'Ingresa tu contraseña.'),
});

type FormValues = z.infer<typeof schema>;

export function LoginPage() {
  const { status, login, can, hasFeature, error: authError } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [submitError, setSubmitError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { email: '', password: '' },
  });

  useEffect(() => {
    if (status === 'ready') {
      const from = (location.state as { from?: string } | null)?.from;
      navigate(from ?? firstAllowedPath(can, hasFeature), { replace: true });
    }
    if (status === 'choosingCompany') navigate('/empresa', { replace: true });
    if (status === 'saasAdmin') navigate('/saas', { replace: true });
  }, [can, hasFeature, location.state, navigate, status]);

  async function onSubmit(values: FormValues) {
    setSubmitError(null);
    try {
      await login(values.email, values.password);
    } catch (error) {
      setSubmitError(error instanceof ApiError ? error.message : 'No se pudo iniciar sesión.');
    }
  }

  return (
    <main className="flex min-h-screen flex-col bg-surface">
      <div className="grid flex-1 lg:grid-cols-[52%_48%]">
        <LoginBrandPanel />
        <section className="flex flex-col justify-center px-6 py-10 sm:px-10 lg:px-14">
          <div className="mx-auto w-full max-w-md">
            <div className="lg:hidden">
              <div className="login-brand-panel -mx-6 -mt-10 mb-8 px-6 py-10 text-white">
                <p className="text-[10px] font-bold uppercase tracking-[0.24em] text-white/70">
                  AGENDA
                </p>
                <h2 className="mt-3 text-2xl font-extrabold tracking-tight">Tu agenda, en orden.</h2>
              </div>
            </div>
            <div className="relative mb-8">
              <span className="block h-1 w-10 rounded-full bg-brand" aria-hidden="true" />
              <div className="absolute -inset-1.5 bg-brand/10 rounded-full blur" />
            </div>
            <h1 className="mt-2 text-3xl font-extrabold tracking-tight text-ink">
              Bienvenido de nuevo
            </h1>
            <p className="mt-1.5 text-sm text-muted">Accede con tu cuenta de la empresa.</p>

            <form className="mt-8 space-y-4" onSubmit={handleSubmit(onSubmit)} noValidate>
              {submitError ?? authError ? (
                <ErrorBanner message={submitError ?? authError ?? ''} />
              ) : null}
              <div className="rounded-xl border border-line bg-panel p-6 shadow-sm">
                <Field label="Correo" htmlFor="login-email" error={errors.email?.message}>
                  <Input
                    id="login-email"
                    type="email"
                    autoComplete="email"
                    {...register('email')}
                  />
                </Field>
                <Field
                  label="Contraseña"
                  htmlFor="login-password"
                  error={errors.password?.message}
                >
                  <Input
                    id="login-password"
                    type="password"
                    autoComplete="current-password"
                    {...register('password')}
                  />
                </Field>
                <p className="mt-3 text-right text-sm">
                  <Link to="/recuperar" className="font-medium text-brand hover:underline">
                    ¿Olvidaste tu contraseña?
                  </Link>
                </p>
              </div>
              <Button type="submit" loading={isSubmitting} loadingLabel="Entrando…" className="w-full mt-4">
                Entrar
              </Button>
            </form>

            <p className="mt-6 text-center text-sm text-muted">
              ¿Aún no tienes cuenta?{' '}
              <Link to="/precios" className="font-medium text-brand hover:underline">
                Ver planes
              </Link>
            </p>
          </div>
        </section>
      </div>
      <PublicFooter />
    </main>
  );
}
