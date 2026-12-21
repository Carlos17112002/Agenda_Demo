import { useMutation, useQuery } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';

import { ApiError } from '../../api/client';
import { apiClient } from '../../api/runtime';
import { Button } from '../../components/ui/Button';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Textarea } from '../../components/ui/Field';
import { Skeleton } from '../../components/ui/Skeleton';

type Survey = {
  company_name: string;
  service_name: string;
  expires_at: string;
  submitted: boolean;
  rating: number | null;
};

export function BookingSurveyPage() {
  const { token = '' } = useParams();
  const [rating, setRating] = useState<number | null>(null);
  const [comment, setComment] = useState('');
  const survey = useQuery({
    queryKey: ['public-booking-survey', token],
    queryFn: () => apiClient.get<Survey>(`/api/v1/public/surveys/${token}/`),
    enabled: Boolean(token),
    gcTime: 0,
  });
  const submit = useMutation({
    mutationFn: () =>
      apiClient.post<{ submitted: boolean; rating: number }>(
        `/api/v1/public/surveys/${token}/`,
        { rating, comment: comment.trim() },
      ),
    onSuccess: () => void survey.refetch(),
  });

  useEffect(() => {
    if (survey.data?.rating) setRating(survey.data.rating);
  }, [survey.data?.rating]);

  const error = submit.error ?? survey.error;
  const message =
    error instanceof ApiError
      ? error.message
      : error
        ? 'No pudimos cargar o enviar la encuesta.'
        : null;

  return (
    <main className="min-h-screen bg-surface px-4 py-12">
      <section className="mx-auto max-w-xl rounded-card border border-line bg-panel p-6 shadow-raised">
        <p className="text-xs font-bold uppercase tracking-widest text-brand">Tu opinión importa</p>
        <h1 className="mt-2 text-2xl font-bold text-ink">
          {survey.data?.company_name ?? 'Encuesta de satisfacción'}
        </h1>
        {survey.isPending ? <Skeleton rows={2} /> : null}
        {message ? <ErrorBanner message={message} onRetry={() => void survey.refetch()} /> : null}
        {survey.isSuccess ? (
          survey.data.submitted ? (
            <div className="mt-5 rounded-lg border border-line bg-surface p-4">
              <p className="font-semibold text-ink">¡Gracias por compartir tu opinión!</p>
              <p className="mt-1 text-sm text-muted">
                Tu calificación para {survey.data.service_name} quedó registrada.
              </p>
            </div>
          ) : (
            <form
              className="mt-5 space-y-4"
              onSubmit={(event) => {
                event.preventDefault();
                if (rating !== null) submit.mutate();
              }}
            >
              <p className="text-sm text-muted">
                ¿Cómo fue tu experiencia con {survey.data.service_name}?
              </p>
              <fieldset>
                <legend className="mb-2 text-sm font-medium text-ink">Calificación</legend>
                <div className="flex flex-wrap gap-2">
                  {[1, 2, 3, 4, 5].map((value) => (
                    <button
                      key={value}
                      type="button"
                      aria-pressed={rating === value}
                      aria-label={`${value} de 5`}
                      className={`h-11 w-11 rounded-full border text-sm font-semibold ${
                        rating === value
                          ? 'border-brand bg-brand text-brand-fg'
                          : 'border-line bg-panel text-ink hover:border-brand'
                      }`}
                      onClick={() => setRating(value)}
                    >
                      {value}
                    </button>
                  ))}
                </div>
              </fieldset>
              <Field label="Comentario (opcional)" htmlFor="survey-comment">
                <Textarea
                  id="survey-comment"
                  maxLength={1000}
                  rows={4}
                  value={comment}
                  onChange={(event) => setComment(event.target.value)}
                />
              </Field>
              <Button type="submit" loading={submit.isPending} disabled={rating === null}>
                Enviar opinión
              </Button>
            </form>
          )
        ) : null}
      </section>
    </main>
  );
}
