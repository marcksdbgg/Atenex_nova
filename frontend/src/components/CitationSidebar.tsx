import type { AnswerClaim, Citation } from '../types/api';

interface CitationSidebarProps {
  citations: Citation[];
  /** Claims of a sentence-id answer: citations are grouped under the claim they support. */
  claims?: AnswerClaim[] | null;
  expectedCount?: number;
  hydrationFailed?: boolean;
  documentTitles?: Readonly<Record<string, string>>;
  selectedDocumentId?: string;
  onSelectDocument?: (documentId: string, pageNumber?: number | null) => void;
}

function compactDocumentId(documentId: string): string {
  return documentId.length > 12 ? `${documentId.slice(0, 8)}…` : documentId;
}

const ANCHOR_LABELS: Readonly<Record<string, { label: string; tone: string }>> = {
  exact: { label: 'Cita literal', tone: 'success' },
  whitespace_only: { label: 'Literal (espacios)', tone: 'success' },
  all_whitespace_only: { label: 'Sin anclaje fiable', tone: 'warning' },
  absent: { label: 'No localizada', tone: 'error' },
  passage_unavailable: { label: 'Pasaje no disponible', tone: 'error' },
  malformed: { label: 'Cita mal formada', tone: 'error' },
};

type CitationGroup = { key: string; claim?: AnswerClaim; title?: string; citations: Citation[] };

function groupByClaim(citations: Citation[], claims: AnswerClaim[] | null | undefined): CitationGroup[] {
  if (!citations.some(citation => typeof citation.claim_index === 'number')) {
    return [{ key: 'all', citations }];
  }
  const claimByIndex = new Map((claims ?? []).map(claim => [claim.index, claim]));
  const groups = new Map<string, CitationGroup>();
  for (const citation of citations) {
    const index = citation.claim_index;
    const key = typeof index === 'number' ? `claim-${index}` : 'other';
    if (!groups.has(key)) {
      groups.set(key, typeof index === 'number'
        ? { key, claim: claimByIndex.get(index), title: `Afirmación ${index + 1}`, citations: [] }
        : { key, title: 'Otras citas', citations: [] });
    }
    groups.get(key)?.citations.push(citation);
  }
  return Array.from(groups.values());
}

export function CitationSidebar({
  citations,
  claims,
  expectedCount = citations.length,
  hydrationFailed = false,
  documentTitles = {},
  selectedDocumentId,
  onSelectDocument,
}: CitationSidebarProps) {
  const hasHydrationFailure = hydrationFailed && expectedCount > 0 && citations.length === 0;
  const hasLiteralQuotes = citations.some(citation => Boolean(citation.quote));
  const groups = groupByClaim(citations, claims);

  return (
    <aside className="query-entity-card query-citation-panel">
      <div className="card__header">
        <div>
          <div className="card__title">Fuentes</div>
          <p className="query-panel-note">
            {hasLiteralQuotes
              ? 'Oraciones literales copiadas por Atenex de los pasajes que cita cada afirmación.'
              : 'Citas exactas devueltas por el generador.'}
          </p>
        </div>
        <span className="badge badge--accent">{hasHydrationFailure ? `${expectedCount}?` : citations.length}</span>
      </div>

      {hasHydrationFailure ? (
        <p className="query-panel-note">
          Falló la carga del detalle: el historial reporta citas, pero no se pudo recuperar el paquete completo.
        </p>
      ) : citations.length === 0 ? (
        <p className="query-panel-note">No se generaron citas para esta respuesta.</p>
      ) : (
        <div className="query-citation-list">
          {groups.map(group => (
            <div key={group.key} className="query-citation-group">
              {group.title ? (
                <div className="query-citation-group__claim">
                  <span className="query-chip">{group.title}</span>
                  {group.claim ? <p className="query-citation-group__text">{group.claim.text}</p> : null}
                </div>
              ) : null}
              {group.citations.map(citation => {
                const documentTitle = documentTitles[citation.document_id]?.trim()
                  || `Documento ${compactDocumentId(citation.document_id)}`;
                const selected = citation.document_id === selectedDocumentId;

                return (
                  <article
                    key={citation.id}
                    className={`query-citation${selected ? ' query-source-card--selected' : ''}`}
                    aria-label={`Cita de ${documentTitle}`}
                  >
                    <div className="query-citation__top">
                      <span className="badge badge--accent">
                        {citation.page_number !== null && citation.page_number !== undefined
                          ? `Página ${citation.page_number}`
                          : 'Cita textual'}
                      </span>
                      {onSelectDocument ? (
                        <button
                          type="button"
                          className="query-source-button"
                          onClick={() => onSelectDocument(citation.document_id, citation.page_number)}
                          aria-pressed={selected}
                          aria-controls="query-document-inspector"
                          aria-label={`Seleccionar ${documentTitle} en el inspector documental`}
                        >
                          <span className="query-source-button__title">{documentTitle}</span>
                          <span className="query-source-button__id" title={citation.document_id}>
                            ID {compactDocumentId(citation.document_id)}
                          </span>
                        </button>
                      ) : (
                        <span className="query-citation__meta">{documentTitle}</span>
                      )}
                    </div>
                    {citation.quote ? (
                      <blockquote className="query-citation__quote">{citation.quote}</blockquote>
                    ) : (
                      <p className="query-citation__snippet">{citation.snippet}</p>
                    )}
                    {citation.anchor || (citation.sentence_ids && citation.sentence_ids.length > 0) ? (
                      <div className="query-citation__footer">
                        {citation.anchor ? (
                          <span className={`badge badge--${ANCHOR_LABELS[citation.anchor]?.tone ?? 'info'}`}>
                            {ANCHOR_LABELS[citation.anchor]?.label ?? citation.anchor}
                          </span>
                        ) : null}
                        {citation.sentence_ids && citation.sentence_ids.length > 0 ? (
                          <span className="query-chip">Oraciones {citation.sentence_ids.join(', ')}</span>
                        ) : null}
                      </div>
                    ) : null}
                    {citation.heading_path && citation.heading_path.length > 0 ? (
                      <div className="query-citation__footer">
                        <span className="query-chip">Sección {citation.heading_path.join(' / ')}</span>
                      </div>
                    ) : null}
                    <div className="query-citation__footer">
                      {citation.node_id ? <span className="query-chip">Nodo {citation.node_id}</span> : null}
                      {citation.char_start !== null && citation.char_start !== undefined && citation.char_end !== null && citation.char_end !== undefined ? (
                        <span className="query-chip">Caracteres {citation.char_start}–{citation.char_end}</span>
                      ) : null}
                      {citation.page_asset_path ? <span className="query-chip">Página visual disponible</span> : null}
                    </div>
                  </article>
                );
              })}
            </div>
          ))}
        </div>
      )}
    </aside>
  );
}
