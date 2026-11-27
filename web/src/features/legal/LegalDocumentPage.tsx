import { useConsent } from '../../consent/ConsentProvider';
import { LEGAL_DOCS, type LegalKind } from './legalContent';
import { LegalLayout } from './LegalLayout';

export function LegalDocumentPage({ kind }: { kind: LegalKind }) {
  const doc = LEGAL_DOCS[kind];
  const { openPreferences } = useConsent();

  return (
    <LegalLayout kind={kind}>
      <h1 className="text-4xl font-extrabold tracking-tight text-ink">{doc.title}</h1>
      <p className="mt-3 leading-relaxed text-muted">{doc.intro}</p>
      {doc.sections.map((section) => (
        <section key={section.heading} className="mt-8">
          <h2 className="text-lg font-bold tracking-tight text-ink">{section.heading}</h2>
          {section.paragraphs.map((paragraph) => (
            <p key={paragraph} className="mt-2 leading-relaxed text-muted">
              {paragraph}
            </p>
          ))}
          {section.table ? (
            <div className="mt-3 overflow-x-auto rounded-card border border-line">
              <table className="w-full border-collapse text-left text-sm">
                <caption className="sr-only">Cookies y almacenamiento que usamos</caption>
                <thead className="bg-surface">
                  <tr>
                    <th className="px-3 py-2 font-semibold text-ink">Nombre</th>
                    <th className="px-3 py-2 font-semibold text-ink">Categoría</th>
                    <th className="px-3 py-2 font-semibold text-ink">Almacenamiento</th>
                    <th className="px-3 py-2 font-semibold text-ink">Finalidad</th>
                  </tr>
                </thead>
                <tbody>
                  {section.table.map(([name, category, storage, purpose]) => (
                    <tr key={name} className="border-t border-line text-muted">
                      <td className="px-3 py-2 font-mono text-xs text-ink">{name}</td>
                      <td className="px-3 py-2">{category}</td>
                      <td className="px-3 py-2">{storage}</td>
                      <td className="px-3 py-2">{purpose}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
        </section>
      ))}
      <p className="mt-10 text-sm text-muted">
        Puedes revisar y cambiar tus elecciones en{' '}
        <button
          type="button"
          onClick={openPreferences}
          className="font-semibold text-brand hover:underline"
        >
          Preferencias de cookies
        </button>
        .
      </p>
    </LegalLayout>
  );
}
