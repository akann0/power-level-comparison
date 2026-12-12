import { Entity, AttributeScore } from '../types';

interface Thx01AttributeResult {
  score_a: number;
  score_b: number;
  confidence_a: number;
  confidence_b: number;
  evidence_a: string;
  evidence_b: string;
}

/* Requests THX-01 attribute scores from the backend. */
async function analyzeComparisonWithTHX01(entityA: Entity, entityB: Entity) {
  const response = await fetch('/api/compare', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ page_a: entityA.pageid, page_b: entityB.pageid }),
  });

  if (!response.ok) {
    const errorText = await response.text();
    throw new Error(`THX-01 service error ${response.status}: ${errorText}`);
  }

  return response.json() as Promise<Record<string, Thx01AttributeResult>>;
}

/* Enhanced attribute extraction combining basic + THX-01 analysis */
export async function enhanceAttributesWithTHX01(
  attributes: AttributeScore[],
  entityA: Entity,
  entityB: Entity
): Promise<AttributeScore[]> {
  try {
    const analysis = await analyzeComparisonWithTHX01(entityA, entityB);

    const scoreA = (name: string) => analysis[name]?.score_a ?? 50;
    const scoreB = (name: string) => analysis[name]?.score_b ?? 50;
    const confidenceA = (name: string) => analysis[name]?.confidence_a ?? 0.3;
    const confidenceB = (name: string) => analysis[name]?.confidence_b ?? 0.3;
    const evidenceA = (name: string) => analysis[name]?.evidence_a;
    const evidenceB = (name: string) => analysis[name]?.evidence_b;

    const thx01Attributes: AttributeScore[] = [
      {
        name: 'Strength',
        category: 'physical',
        scoreA: scoreA('strength'),
        scoreB: scoreB('strength'),
        confidenceA: confidenceA('strength'),
        confidenceB: confidenceB('strength'),
        evidenceA: evidenceA('strength'),
        evidenceB: evidenceB('strength'),
      },
      {
        name: 'Speed',
        category: 'physical',
        scoreA: scoreA('speed'),
        scoreB: scoreB('speed'),
        confidenceA: confidenceA('speed'),
        confidenceB: confidenceB('speed'),
        evidenceA: evidenceA('speed'),
        evidenceB: evidenceB('speed'),
      },
      {
        name: 'Intelligence',
        category: 'mental',
        scoreA: scoreA('intelligence'),
        scoreB: scoreB('intelligence'),
        confidenceA: confidenceA('intelligence'),
        confidenceB: confidenceB('intelligence'),
        evidenceA: evidenceA('intelligence'),
        evidenceB: evidenceB('intelligence'),
      },
      {
        name: 'Influence',
        category: 'contextual',
        scoreA: scoreA('influence'),
        scoreB: scoreB('influence'),
        confidenceA: confidenceA('influence'),
        confidenceB: confidenceB('influence'),
        evidenceA: evidenceA('influence'),
        evidenceB: evidenceB('influence'),
      },
    ];

    return [...attributes, ...thx01Attributes];
  } catch (error) {
    console.error('THX-01 analysis failed:', error);
    alert('THX-01 analysis failed: ' + (error instanceof Error ? error.message : error));
    return attributes;
  }
}

