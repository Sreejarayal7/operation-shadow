import { api } from './api'

export interface ImportRun {
  id: string
  status: 'running' | 'completed' | 'failed'
  total_records: number
  imported_records: number
  failed_records: number
  errors: unknown[]
  details: Record<string, unknown>
  started_at: string
  finished_at: string | null
}

export interface Dataset {
  id: string
  name: string
  description: string | null
  source_name: string
  source_url: string | null
  license_note: string | null
  is_synthetic: boolean
  created_at: string
  total_records: number
  splits: Record<string, number>
  last_import: ImportRun | null
}

export interface FileSplitCount {
  source_file: string
  split: string | null
  count: number
}

export interface DatasetUsage {
  cases: number
  evidence_items: number
  evidence_by_status: Record<string, number>
  mentions_by_type: Record<string, number>
  candidate_links_by_status: Record<string, number>
}

export interface DatasetDetail extends Dataset {
  by_file_and_split: FileSplitCount[]
  usage: DatasetUsage
}

export interface DatasetRecord {
  id: string
  record_key: string
  source_file: string
  source_record_id: string
  split: 'development' | 'test' | null
  payload: Record<string, string | null>
  raw_payload: Record<string, string | null>
}

export interface RecordList {
  items: DatasetRecord[]
  total: number
  limit: number
  offset: number
}

export interface RecordUsage {
  evidence_id: string
  evidence_title: string
  case_id: string
  case_title: string
}

export interface RecordDetail extends DatasetRecord {
  used_in: RecordUsage[]
}

export interface EvaluationMetrics {
  tp: number
  fp: number
  fn: number
  tn: number
  precision: number
  recall: number
  f1: number
}

export interface EvaluationRow {
  id: string
  split: 'development' | 'test'
  method: string
  threshold: number | null
  metrics: EvaluationMetrics
  result_file: string
  result_sha256: string
  details: { kind?: string; descriptive_only?: boolean; engine_config_version?: string | null }
  created_at: string
}

export interface EvaluationList {
  items: EvaluationRow[]
  note: string
}

export interface RecordListParams {
  q?: string
  split?: 'development' | 'test'
  source_file?: string
  limit?: number
  offset?: number
}

export async function fetchDatasets(): Promise<Dataset[]> {
  const { data } = await api.get<Dataset[]>('/datasets')
  return data
}

export async function fetchDataset(datasetId: string): Promise<DatasetDetail> {
  const { data } = await api.get<DatasetDetail>(`/datasets/${datasetId}`)
  return data
}

export async function fetchRecords(datasetId: string, params: RecordListParams): Promise<RecordList> {
  const { data } = await api.get<RecordList>(`/datasets/${datasetId}/records`, {
    params: { ...params, q: params.q || undefined },
  })
  return data
}

export async function fetchRecord(datasetId: string, recordKey: string): Promise<RecordDetail> {
  const { data } = await api.get<RecordDetail>(
    `/datasets/${datasetId}/records/${encodeURIComponent(recordKey)}`,
  )
  return data
}

export async function fetchImports(datasetId: string): Promise<ImportRun[]> {
  const { data } = await api.get<ImportRun[]>(`/datasets/${datasetId}/imports`)
  return data
}

export async function fetchEvaluations(datasetId: string): Promise<EvaluationList> {
  const { data } = await api.get<EvaluationList>(`/datasets/${datasetId}/evaluations`)
  return data
}