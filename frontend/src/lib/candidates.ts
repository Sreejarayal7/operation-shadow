import { api } from './api'
import type { EntityType } from './evidence'

export type CandidateStatus = 'pending' | 'accepted' | 'rejected'

export interface EntitySummary {
  id: string
  entity_type: EntityType
  canonical_value: string
  normalized_value: string
  mention_count: number
}

export interface Candidate {
  id: string
  case_id: string
  entity_type: EntityType
  status: CandidateStatus
  similarity_score: number
  config_version: string
  created_at: string
  decided_by: string | null
  decided_at: string | null
  decision_note: string | null
  entity_a: EntitySummary
  entity_b: EntitySummary
}

export interface CandidateList {
  items: Candidate[]
  total: number
  limit: number
  offset: number
  score_meaning: string
}

export interface SourceMention {
  evidence_id: string
  evidence_title: string
  surface_text: string
  start_char: number | null
  end_char: number | null
  extractor: 'spacy' | 'rule' | 'structured'
}

export interface Measure {
  name: string
  label: string
  similarity: number
  scored: boolean
  used: boolean
  detail: string
}

export interface DiffSegment {
  op: 'equal' | 'replace' | 'insert' | 'delete'
  a: string
  b: string
}

export interface AttributeComparison {
  name: string
  weight: number
  effective_weight: number
  a_value: string
  b_value: string
  similarity: number
  measures: Measure[]
  diff: DiffSegment[]
  note: string | null
}

export interface MissingAttribute {
  name: string
  weight: number
  reason: string
}

export interface Explanation {
  entity_type: EntityType
  config_version: string
  score: number
  score_meaning: string
  threshold: number
  original: { a: string; b: string }
  normalized: { a: string; b: string }
  attributes: AttributeComparison[]
  missing: MissingAttribute[]
  coverage: number
  summary: string
  settings: Record<string, unknown>
}

export interface CandidateDetail extends Candidate {
  explanation: Explanation
  sources_a: SourceMention[]
  sources_b: SourceMention[]
}

export interface GenerationSummary {
  compared_pairs: number
  created: number
  updated: number
  unchanged: number
  removed_stale: number
  kept_decided: number
  skipped_types: Record<string, number>
}

export interface CandidateListParams {
  status?: CandidateStatus
  entity_type?: EntityType
  limit?: number
  offset?: number
}

const base = (caseId: string) => `/cases/${caseId}/candidates`

export async function fetchCandidates(
  caseId: string,
  params: CandidateListParams,
): Promise<CandidateList> {
  const { data } = await api.get<CandidateList>(base(caseId), { params })
  return data
}

export async function fetchCandidate(caseId: string, candidateId: string): Promise<CandidateDetail> {
  const { data } = await api.get<CandidateDetail>(`${base(caseId)}/${candidateId}`)
  return data
}

export async function generateCandidates(caseId: string): Promise<GenerationSummary> {
  const { data } = await api.post<GenerationSummary>(`${base(caseId)}/generate`)
  return data
}

export async function decideCandidate(
  caseId: string,
  candidateId: string,
  decision: 'accept' | 'reject',
  note?: string,
): Promise<Candidate> {
  const { data } = await api.post<Candidate>(`${base(caseId)}/${candidateId}/decision`, {
    decision,
    confirm: true,
    note: note || null,
  })
  return data
}

export async function reconsiderCandidate(
  caseId: string,
  candidateId: string,
  note: string,
): Promise<Candidate> {
  const { data } = await api.post<Candidate>(`${base(caseId)}/${candidateId}/reconsider`, {
    confirm: true,
    note,
  })
  return data
}