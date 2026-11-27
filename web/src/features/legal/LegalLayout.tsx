import { useQuery } from '@tanstack/react-query';
import type { ReactNode } from 'react';

import { queryKeys } from '../../api/queryKeys';
import { publicAccountsApi } from '../../api/runtime';
import { Button } from '../../components/ui/Button';
import { PublicFooter } from '../public/PublicFooter';
import { PublicHeader } from '../public/PublicHeader';
import { LEGAL_DOCS, type LegalKind } from './legalContent';

function formatDate(value: string) {
  const [year, month, day] = value.split('-');
  if (!year || !month || !day) return value;
  return `${day}-${month}-${year}`;
}

export function LegalLayout({ kind, children }: { kind: LegalKind; children: ReactNode }) {
  const legalQuery = useQuery({
    queryKey: queryKeys.publicLegal(),
    queryFn: () => publicAccountsApi.legal(),
  });
  const doc = LEGAL_DOCS[kind];
  const legal = legalQuery.data;

  return (
    <div className="app-shell min-h-screen">
      <PublicHeader />
      <main className="mx-auto max-w-3xl px-6 pb-10">
        {legalQuery.isError ? (
          <div className="mt-4 flex flex-col gap-3 rounded-card border border-line bg-panel p-4 text-sm text-muted">
            <p>No pudimos cargar los datos del responsable.</p>
            <Button variant="secondary" onClick={() => legalQuery.refetch()}>
              Reintentar
            </Button>
          </div>
        ) : legal ? (
          <dl className="mt-4 grid gap-2 rounded-card border border-line bg-panel p-4 text-sm text-muted sm:grid-cols-2">
            {legal.legal_name ? (
              <div className="sm:col-span-2">
                <dt className="text-[11px] font-bold uppercase tracking-[0.12em]">Responsable</dt>
                <dd className="font-semibold text-ink">{legal.legal_name}</dd>
              </div>
            ) : null}
            {legal.tax_id ? (
              <div>
                <dt className="text-[11px] font-bold uppercase tracking-[0.12em]">RUT</dt>
                <dd>{legal.tax_id}</dd>
              </div>
            ) : null}
            {legal.address ? (
              <div>
                <dt className="text-[11px] font-bold uppercase tracking-[0.12em]">Dirección</dt>
                <dd>{legal.address}</dd>
              </div>
            ) : null}
            {legal.contact_email ? (
              <div>
                <dt className="text-[11px] font-bold uppercase tracking-[0.12em]">Correo</dt>
                <dd>{legal.contact_email}</dd>
              </div>
            ) : null}
            {legal.phone ? (
              <div>
                <dt className="text-[11px] font-bold uppercase tracking-[0.12em]">Teléfono</dt>
                <dd>{legal.phone}</dd>
              </div>
            ) : null}
          </dl>
        ) : null}
        {legal ? (
          <p className="mt-3 text-xs font-semibold uppercase tracking-[0.12em] text-muted">
            Versión {legal[doc.versionKey]} · Vigente desde {formatDate(legal.effective_date)}
          </p>
        ) : null}
        <article className="mt-6">{children}</article>
      </main>
      <PublicFooter />
    </div>
  );
}
