export function normalizeAssistantText(text: string, language: string): string {
  const normalized = text.trim();
  if (!normalized) return normalized;

  const cleaned = normalized
    .replace(/^\*{3,}\s*/gm, '')
    .replace(/^#{1,6}\s*/gm, '')
    .replace(/^\s*[-*]\s+/gm, '• ')
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/\*([^*\n]+)\*/g, '$1')
    .replace(/\r\n/g, '\n')
    .replace(/\n{3,}/g, '\n\n');

  if (language.startsWith('es')) {
    if (/^the evidence supports\s*:/i.test(cleaned)) {
      return cleaned.replace(/^the evidence supports\s*:/i, 'Evidencia principal:').replace(/;\s*/g, ';\n');
    }
    if (/^i could not find grounded evidence for this query\.?$/i.test(cleaned)) {
      return 'No encontre evidencia suficiente para responder con fundamento.';
    }
    if (/^i could not produce a grounded answer\.?$/i.test(cleaned)) {
      return 'No pude producir una respuesta fundamentada con la evidencia disponible.';
    }
  }

  return cleaned.replace(/;\s*/g, ';\n');
}

export function summarizeAssistantText(text: string, language: string, maxLength = 260): string {
  const normalized = normalizeAssistantText(text, language).replace(/\s+/g, ' ').trim();
  if (!normalized || normalized.length <= maxLength) {
    return normalized;
  }

  const sentences = normalized.match(/[^.!?…]+[.!?…]+/g);
  if (sentences && sentences.length > 0) {
    const summary = sentences.slice(0, 2).join(' ').trim();
    if (summary.length >= 120) {
      return summary.length > maxLength ? `${summary.slice(0, maxLength - 1).trimEnd()}…` : summary;
    }
  }

  const cutoff = normalized.lastIndexOf('. ', maxLength);
  const fallback = cutoff > 120 ? normalized.slice(0, cutoff + 1) : normalized.slice(0, maxLength);
  return `${fallback.trimEnd()}…`;
}

export type AnswerTextSegment =
  | { kind: 'text'; text: string }
  | { kind: 'marker'; text: string; indices: number[] };

const CITATION_MARKER = /\[(\d+(?:\s*,\s*\d+)*)\]/g;

/** Splits answer text into plain text and ``[n]`` / ``[n, m]`` evidence markers (1-based evidence positions). */
export function splitCitationMarkers(text: string): AnswerTextSegment[] {
  const segments: AnswerTextSegment[] = [];
  let last = 0;
  for (const match of text.matchAll(CITATION_MARKER)) {
    const start = match.index ?? 0;
    if (start > last) segments.push({ kind: 'text', text: text.slice(last, start) });
    const indices = match[1].split(',').map(value => Number.parseInt(value.trim(), 10)).filter(Number.isFinite);
    segments.push({ kind: 'marker', text: match[0], indices });
    last = start + match[0].length;
  }
  if (last < text.length) segments.push({ kind: 'text', text: text.slice(last) });
  return segments;
}
