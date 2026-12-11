import { useState } from 'react';

import { ApiError } from '../../api/client';
import type { ImportResource, ImportResult } from '../../api/imports';
import { importsApi } from '../../api/runtime';
import { useAuth } from '../../auth/AuthProvider';
import { Button } from '../../components/ui/Button';
import { ErrorBanner } from '../../components/ui/ErrorBanner';
import { Field, Input, Select } from '../../components/ui/Field';
import { PageHeader } from '../../components/ui/PageHeader';

const resourceDetails: Array<{
  value: ImportResource;
  label: string;
  permission: string;
  feature: string;
  columns: string;
}> = [
  {
    value: 'customers',
    label: 'Clientes',
    permission: 'customers.write',
    feature: 'customers',
    columns: 'first_name, last_name, email, phone, document_id, birth_date, address, notes, tags, active',
  },
  {
    value: 'services',
    label: 'Servicios',
    permission: 'catalog.write',
    feature: 'catalog',
    columns: 'name, duration_minutes, price, description, buffer_before_minutes, buffer_after_minutes, branch_codes, active',
  },
  {
    value: 'workers',
    label: 'Trabajadores',
    permission: 'workforce.write',
    feature: 'workforce',
    columns: 'first_name, branch_codes, last_name, email, phone, job_title, color, active',
  },
  {
    value: 'branches',
    label: 'Sucursales',
    permission: 'branches.manage',
    feature: 'branches',
    columns: 'name, code, address, timezone, active',
  },
];

export function BulkImportPage() {
  const { can, hasFeature } = useAuth();
  const availableResources = resourceDetails.filter(
    (resource) => can(resource.permission) && hasFeature(resource.feature),
  );
  const [resource, setResource] = useState<ImportResource | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [working, setWorking] = useState<'preview' | 'import' | null>(null);

  const selectedResource =
    availableResources.find((item) => item.value === resource) ?? availableResources[0];
  const activeResource = selectedResource?.value;

  function resetFile(nextFile: File | null) {
    setFile(nextFile);
    setResult(null);
    setError(null);
  }

  async function preview() {
    if (!file || !activeResource) return;
    setWorking('preview');
    setError(null);
    try {
      setResult(await importsApi.preview(activeResource, file));
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : 'No se pudo validar el archivo.');
    } finally {
      setWorking(null);
    }
  }

  async function importData() {
    if (!file || !activeResource || !result?.valid) return;
    setWorking('import');
    setError(null);
    try {
      setResult(await importsApi.import(activeResource, file));
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : 'No se pudo completar la importación.');
    } finally {
      setWorking(null);
    }
  }

  return (
    <section>
      <PageHeader
        title="Importar datos"
        description="Carga registros de forma controlada. Primero revisa el archivo; no se guardará nada hasta que confirmes la importación."
      />

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(18rem,0.8fr)]">
        <div className="space-y-5 rounded-card border border-line bg-panel p-5 shadow-raised">
          {availableResources.length === 0 ? (
            <p className="text-sm text-muted">
              Tu usuario no tiene permisos para importar datos de los módulos disponibles.
            </p>
          ) : (
            <>
              <Field label="Tipo de datos" htmlFor="import-resource">
                <Select
                  id="import-resource"
                  value={activeResource ?? ''}
                  disabled={working !== null}
                  onChange={(event) => {
                    setResource(event.target.value as ImportResource);
                    setResult(null);
                    setError(null);
                  }}
                >
                  {availableResources.map((item) => (
                    <option key={item.value} value={item.value}>{item.label}</option>
                  ))}
                </Select>
              </Field>
              <Field
                label="Archivo CSV o Excel"
                htmlFor="import-file"
                hint="Máximo 2 MB, 500 filas y 50 columnas. Usa UTF-8 para archivos CSV."
              >
                <Input
                  id="import-file"
                  type="file"
                  accept=".csv,.xlsx"
                  disabled={working !== null}
                  onChange={(event) => resetFile(event.target.files?.[0] ?? null)}
                />
              </Field>

              {error ? <ErrorBanner message={error} /> : null}
              {result ? (
                <div
                  className={`rounded-control border p-4 text-sm ${
                    result.valid
                      ? 'border-success/30 bg-success/5 text-ink'
                      : 'border-danger/30 bg-danger/5 text-ink'
                  }`}
                  aria-live="polite"
                >
                  {result.valid ? (
                    <p>
                      Archivo válido: {result.row_count} filas listas para importar.
                      {result.created > 0
                        ? ` Se import${result.created === 1 ? 'ó' : 'aron'} ${result.created} registro${result.created === 1 ? '' : 's'}.`
                        : ''}
                    </p>
                  ) : (
                    <>
                      <p className="font-semibold">No se importaron datos. Corrige estos errores:</p>
                      <ul className="mt-2 list-disc space-y-1 pl-5">
                        {result.errors.map((item, index) => (
                          <li key={`${item.row}-${index}`}>
                            {item.row > 0 ? `Fila ${item.row}: ` : ''}{item.messages.join(' ')}
                          </li>
                        ))}
                      </ul>
                    </>
                  )}
                  {result.preview?.length ? (
                    <div className="mt-3 overflow-x-auto">
                      <table className="min-w-full text-left text-xs">
                        <thead>
                          <tr>
                            <th className="pr-3">Fila</th>
                            <th>Datos</th>
                          </tr>
                        </thead>
                        <tbody>
                          {result.preview.map((item) => (
                            <tr key={item.row} className="border-t border-line">
                              <td className="py-2 pr-3">{item.row}</td>
                              <td className="py-2">
                                {Object.entries(item.values)
                                  .filter(([, value]) => value)
                                  .map(([key, value]) => `${key}: ${value}`)
                                  .join(' · ')}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : null}
                </div>
              ) : null}

              <div className="flex flex-wrap gap-2">
                <Button
                  type="button"
                  variant="secondary"
                  onClick={() => void preview()}
                  disabled={!file || working !== null}
                  loading={working === 'preview'}
                  loadingLabel="Revisando archivo…"
                >
                  Revisar archivo
                </Button>
                <Button
                  type="button"
                  onClick={() => void importData()}
                  disabled={!result?.valid || result.created > 0 || working !== null}
                  loading={working === 'import'}
                  loadingLabel="Importando…"
                >
                  Confirmar importación
                </Button>
              </div>
            </>
          )}
        </div>

        <aside className="h-fit rounded-card border border-line bg-surface p-5">
          <h2 className="text-sm font-bold text-ink">Columnas aceptadas</h2>
          <p className="mt-2 break-words font-mono text-xs leading-relaxed text-muted">
            {selectedResource?.columns ?? 'Selecciona un módulo con permiso de importación.'}
          </p>
          {activeResource === 'workers' ? (
            <p className="mt-3 text-xs leading-relaxed text-muted">
              Los trabajadores se crean como perfiles, sin cuenta ni contraseña. Usa códigos de sucursal existentes, separados por | o ;.
            </p>
          ) : activeResource === 'services' ? (
            <p className="mt-3 text-xs leading-relaxed text-muted">
              Las sucursales son opcionales; sin códigos, el servicio estará disponible en todas.
            </p>
          ) : null}
        </aside>
      </div>
    </section>
  );
}
