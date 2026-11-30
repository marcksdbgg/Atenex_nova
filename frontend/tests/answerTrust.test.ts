import assert from 'node:assert/strict';
import { describe, it } from 'node:test';

import {
  assessAnswerTrust,
  formatVerificationIssues,
  getAnswerVerificationPresentation,
} from '../src/components/answerTrust.ts';

describe('answer trust presentation', () => {
  it('keeps unverified and conflicting answers in an error state even with strong metrics', () => {
    assert.equal(assessAnswerTrust('unverified', 0.99, 12)?.tone, 'error');
    assert.equal(assessAnswerTrust('conflicting', 0.99, 12)?.tone, 'error');
  });

  it('provides semantic labels for every supported verdict and for missing detail', () => {
    assert.equal(getAnswerVerificationPresentation('verified').label, 'Verificada');
    assert.equal(getAnswerVerificationPresentation('partially_verified').tone, 'warning');
    assert.equal(getAnswerVerificationPresentation(undefined).key, 'unavailable');
    assert.equal(assessAnswerTrust(undefined, undefined, undefined), null);
  });

  it('turns verifier codes into deduplicated, understandable Spanish messages', () => {
    assert.deepEqual(
      formatVerificationIssues(['missing_citations', 'missing_citations', 'unresolved_contradiction', 'none']),
      [
        'No se generaron citas explícitas para respaldar la respuesta.',
        'La evidencia contiene una contradicción que la respuesta no resolvió.',
      ],
    );
  });
});

describe('sentence-id verification decision', () => {
  it('labels qualified answers and abstentions from the decision, over the verdict', () => {
    assert.equal(getAnswerVerificationPresentation('partially_verified', 'qualified').label, 'Con salvedades');
    assert.equal(getAnswerVerificationPresentation('unverified', 'abstain').label, 'Abstención');
    assert.equal(getAnswerVerificationPresentation('verified', 'answer').key, 'verified');
    assert.equal(getAnswerVerificationPresentation('verified', null).key, 'verified');
  });

  it('warns on abstentions and qualified answers instead of flagging them as errors', () => {
    assert.equal(assessAnswerTrust('unverified', 0, 0, 'abstain')?.title, 'Abstención');
    assert.equal(assessAnswerTrust('unverified', 0, 0, 'abstain')?.tone, 'warning');
    assert.equal(assessAnswerTrust('partially_verified', 0.5, 2, 'qualified')?.title, 'Con salvedades');
    assert.equal(assessAnswerTrust('unverified', 0.99, 12)?.tone, 'error');
  });

  it('explains the verification issue codes of sentence-id answers', () => {
    const messages = formatVerificationIssues([
      'insufficient_evidence', 'unanchored_claims', 'strong_numeric_mismatch', 'source_discrepancy',
      'insufficiency_declared',
    ]);
    assert.equal(messages.length, 5);
    assert.ok(messages.every(message => !message.startsWith('El verificador señaló')));
  });
});

describe('citation markers', () => {
  it('splits [n] and [n, m] markers out of the answer text', async () => {
    const { splitCitationMarkers } = await import('../src/components/chatMessageText.ts');
    assert.deepEqual(splitCitationMarkers('Plazo de tres días [2]. Otra [1, 3]'), [
      { kind: 'text', text: 'Plazo de tres días ' },
      { kind: 'marker', text: '[2]', indices: [2] },
      { kind: 'text', text: '. Otra ' },
      { kind: 'marker', text: '[1, 3]', indices: [1, 3] },
    ]);
    assert.deepEqual(splitCitationMarkers('sin marcas'), [{ kind: 'text', text: 'sin marcas' }]);
  });
});
