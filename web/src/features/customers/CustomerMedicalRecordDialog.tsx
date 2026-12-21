import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';

import { ApiError } from '../../api/client';
import type { Customer } from '../../api/customers';
import { customersApi } from '../../api/runtime';
import { queryKeys } from '../../api/queryKeys';
import { useAuth } from '../../auth/AuthProvider';
import { Button } from '../../components/ui/Button';
import { Dialog } from '../../components/ui/Dialog';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Textarea } from '../../components/ui/Field';
import { Skeleton } from '../../components/ui/Skeleton';

export function CustomerMedicalRecordDialog({
  customer,
  onClose,
}: {
  customer: Customer | null;
  onClose: () => void;
}) {
  const { company, can } = useAuth();
  const queryClient = useQueryClient();
  const queryKey = queryKeys.customerMedicalRecord(company?.id ?? '', customer?.id ?? '');
  const [allergies, setAllergies] = useState('');
  const [relevantHistory, setRelevantHistory] = useState('');
  const [notes, setNotes] = useState('');
  const [consentGiven, setConsentGiven] = useState(false);
  const canWrite = can('customers.medical.write');

  const query = useQuery({
    queryKey,
    queryFn: () => customersApi.medicalRecord(customer!.id),
    enabled: Boolean(company && customer),
    gcTime: 0,
  });

  useEffect(() => {
    if (!query.data) return;
    setAllergies(query.data.allergies);
    setRelevantHistory(query.data.relevant_history);
    setNotes(query.data.notes);
    setConsentGiven(query.data.consented);
  }, [query.data]);

  const save = useMutation({
    mutationFn: () =>
      customersApi.saveMedicalRecord(customer!.id, {
        allergies,
        relevant_history: relevantHistory,
        notes,
        consent_given: consentGiven,
      }),
    onSuccess: (record) => {
      queryClient.setQueryData(queryKey, record);
      void queryClient.invalidateQueries({ queryKey });
    },
  });

  const error = query.error ?? save.error;
  const errorMessage =
    error instanceof ApiError
      ? error.message
      : error
        ? 'No se pudo procesar la ficha médica.'
        : null;

  if (!customer) {
    return (
      <Dialog open={false} onOpenChange={() => onClose()} title="Ficha médica">
        <span />
      </Dialog>
    );
  }

  return (
    <Dialog
      open
      onOpenChange={(next) => {
        if (!next) onClose();
      }}
      title={`Ficha médica de ${customer.display_name}`}
      description="Información confidencial. El acceso y los cambios quedan registrados."
      footer={
        canWrite ? (
          <>
            <Button variant="secondary" onClick={onClose}>Cerrar</Button>
            <Button
              loading={save.isPending}
              disabled={!consentGiven && !query.data?.consented}
              onClick={() => save.mutate()}
            >
              Guardar ficha
            </Button>
          </>
        ) : undefined
      }
    >
      {query.isPending ? <Skeleton rows={3} /> : null}
      {errorMessage ? (
        <ErrorBanner
          message={errorMessage}
          onRetry={query.isError ? () => void query.refetch() : undefined}
        />
      ) : null}
      {query.isSuccess ? (
        <div className="space-y-4">
          {query.data.consented_at ? (
            <p className="text-xs text-muted">
              Consentimiento registrado: {new Date(query.data.consented_at).toLocaleString('es-CL')}
              {query.data.consent_version ? ` · ${query.data.consent_version}` : ''}
            </p>
          ) : null}
          {canWrite && !query.data.consented ? (
            <label className="flex items-start gap-2 rounded-lg border border-line bg-surface p-3 text-sm text-ink">
              <input
                type="checkbox"
                checked={consentGiven}
                onChange={(event) => setConsentGiven(event.target.checked)}
              />
              <span>Confirmo que el cliente otorgó consentimiento para registrar esta información.</span>
            </label>
          ) : null}
          {canWrite && query.data.consented ? (
            <label className="flex items-center gap-2 text-sm text-muted">
              <input
                type="checkbox"
                checked={consentGiven}
                onChange={(event) => setConsentGiven(event.target.checked)}
              />
              El cliente mantiene su consentimiento
            </label>
          ) : null}
          {!consentGiven ? (
            <p className="rounded-lg border border-line bg-surface p-3 text-sm text-muted">
              No hay consentimiento vigente. Al revocarlo, los datos médicos guardados se eliminan.
            </p>
          ) : (
            <>
              <Field label="Alergias" htmlFor="medical-allergies">
                <Textarea
                  id="medical-allergies"
                  value={allergies}
                  readOnly={!canWrite}
                  onChange={(event) => setAllergies(event.target.value)}
                  rows={2}
                />
              </Field>
              <Field label="Antecedentes relevantes" htmlFor="medical-history">
                <Textarea
                  id="medical-history"
                  value={relevantHistory}
                  readOnly={!canWrite}
                  onChange={(event) => setRelevantHistory(event.target.value)}
                  rows={3}
                />
              </Field>
              <Field label="Notas" htmlFor="medical-notes">
                <Textarea
                  id="medical-notes"
                  value={notes}
                  readOnly={!canWrite}
                  onChange={(event) => setNotes(event.target.value)}
                  rows={3}
                />
              </Field>
            </>
          )}
        </div>
      ) : null}
    </Dialog>
  );
}
