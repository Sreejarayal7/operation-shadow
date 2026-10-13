import { api } from './api'

export type EvidenceType =
  | 'incident_report'
  | 'witness_statement'
  | 'vehicle_sighting'
  | 'location_sighting'
export type EvidenceStatus = 'queued' | 'processing' | 'processed' | 'failed'
export type TimeCertainty = 'exact' | 'approximate' | 'unknown'
export type EntityType = 'PERSON' | 'LOCATION' | 'ORG' | 'PHONE' | 'VEHICLE'

export const EVIDENCE_TYPE_LABELS: Record<EvidenceType, string> = {
  incident_report: 'Incident report',
  witness_statement: 'Witness statement',
  vehicle_sighting: 'Vehicle sighting',
  location_sighting: 'Location sighting',
}

export const ENTITY_TYPE_LABELS: Record<EntityType, string> = {
  PERSON: 'Person',
  LOCATION: 'Location',
  ORG: 'Organisation',
  PHONE: 'Phone',
  VEHICLE: 'Vehicle',
}

export interface EvidenceItem {
  id: string
  case_id: string
  evidence_type: EvidenceType
  title: string
  raw_text: string
  event_time: string | null
  time_certainty: TimeCertainty
  location_text: string | null
  meta: Record<string, string | number>
  source: 'manual' | 'upload' | 'dataset' | 'synthetic'
  original_filename: string | null
  status: EvidenceStatus
  processing_error: string | null
  created_by: string
  created_at: string
  updated_at: string
}

export interface EvidenceList {
  items: EvidenceItem[]
  total: number
  limit: number
  offset: number
}

export interface EvidenceListParams {
  q?: string
  evidence_type?: EvidenceType
  status?: EvidenceStatus
  limit?: number
  offset?: number
}

export interface EvidenceCreateBody {
  evidence_type: EvidenceType
  title: string
  raw_text?: string
  event_time?: string
  time_certainty?: TimeCertainty
  location_text?: string
  vehicle_plate?: string
  vehicle_description?: string
}

export interface EvidenceChanges {
  title?: string
  raw_text?: string
  event_time?: string | null
  time_certainty?: TimeCertainty
  location_text?: string | null
}

export interface Mention {
  id: string
  entity_id: string
  entity_type: EntityType
  surface_text: string
  normalized_value: string
  start_char: number | null
  end_char: number | null
  extractor: 'spacy' | 'rule' | 'structured'
  extractor_confidence: number | null
}

export interface MentionList {
  evidence_status: EvidenceStatus
  items: Mention[]
}

const base = (caseId: string) => `/cases/${caseId}/evidence`

export async function fetchEvidenceList(
  caseId: string,
  params: EvidenceListParams,
): Promise<EvidenceList> {
  const { data } = await api.get<EvidenceList>(base(caseId), {
    params: { ...params, q: params.q || undefined },
  })
  return data
}

export async function fetchEvidence(caseId: string, evidenceId: string): Promise<EvidenceItem> {
  const { data } = await api.get<EvidenceItem>(`${base(caseId)}/${evidenceId}`)
  return data
}

export async function createEvidence(
  caseId: string,
  body: EvidenceCreateBody,
): Promise<EvidenceItem> {
  const { data } = await api.post<EvidenceItem>(base(caseId), body)
  return data
}

export async function uploadEvidence(
  caseId: string,
  evidenceType: 'incident_report' | 'witness_statement',
  file: File,
  title?: string,
): Promise<EvidenceItem> {
  const form = new FormData()
  form.append('evidence_type', evidenceType)
  if (title) form.append('title', title)
  form.append('file', file)
  // The browser sets the multipart Content-Type (with its boundary) automatically.
  const { data } = await api.post<EvidenceItem>(`${base(caseId)}/upload`, form)
  return data
}

export async function updateEvidence(
  caseId: string,
  evidenceId: string,
  changes: EvidenceChanges,
): Promise<EvidenceItem> {
  const { data } = await api.patch<EvidenceItem>(`${base(caseId)}/${evidenceId}`, changes)
  return data
}

export async function deleteEvidence(caseId: string, evidenceId: string): Promise<void> {
  await api.delete(`${base(caseId)}/${evidenceId}`)
}

export async function fetchMentions(caseId: string, evidenceId: string): Promise<MentionList> {
  const { data } = await api.get<MentionList>(`${base(caseId)}/${evidenceId}/mentions`)
  return data
}

export async function reprocessEvidence(caseId: string, evidenceId: string): Promise<EvidenceItem> {
  const { data } = await api.post<EvidenceItem>(`${base(caseId)}/${evidenceId}/process`)
  return data
}