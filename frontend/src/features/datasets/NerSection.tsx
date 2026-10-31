import { useMemo, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Card } from '../../components/ui/Card'
import DataTable from '../../components/ui/DataTable'
import type { Column } from '../../components/ui/DataTable'
import type { EvaluationRow } from '../../lib/datasets'

type Mapping = 'strict' | 'broad'
type NerType = 'PERSON' | 'LOCATION' | 'ORG' | 'ALL'

interface NerMetrics {
  gold: number
  predicted: number
  tp: number
  fp: number
  fn: number
  precision: number
  recall: number
  f1: number
  fp_exact_span_other_label?: number
}

interface NerDetails {
  kind: 'ner'
  mapping: Mapping
  entity_type: NerType
  model: string
  sentences: number
  label_mapping: Record<string, string>
  span_match: string
}

interface NerRow {
  id: string
  type: NerType
  mapping: Mapping
  metrics: NerMetrics
  details: NerDetails
  resultFile: string
  sha: string
}

const TYPE_ORDER: NerType[] = ['PERSON', 'LOCATION', 'ORG', 'ALL']
const TYPE_LABELS: Record<NerType, string> = {
  PERSON: 'Person',
  LOCATION: 'Location',
  ORG: 'Organisation',
  ALL: 'All three (micro-average)',
}
const MAPPING_LABELS: Record<Mapping, string> = {
  strict: 'Strict: only "location" counts as a location',
  broad: 'Broad: "building" also counts as a location',
}
const LIMITS = [
  'The model is pretrained. It was not trained or tuned on Few-NERD here.',
  'A prediction is correct only if its span and its type both match exactly.',
  'Few-NERD marks entities without begin and inside markers, so two adjacent entities of the same type count as one.',
  'Few-NERD is Wikipedia text. It is not witness statements or incident reports, so these numbers do not predict how well extraction works on case evidence.',
  'Few-NERD and the model follow different labelling rules, so part of the gap is disagreement about labels and not model quality.',
  'Phone numbers and vehicle plates come from our own pattern rules. They are not measured here because no public labelled data exists for them.',
]

const fmt = (value: number) => value.toFixed(4)
const count = (value: number) => value.toLocaleString()

const columns: Column<NerRow>[] = [
  { header: 'Type', render: (row) => TYPE_LABELS[row.type] },
  { header: 'Gold', render: (row) => count(row.metrics.gold) },
  { header: 'Predicted', render: (row) => count(row.metrics.predicted) },
  { header: 'TP', render: (row) => count(row.metrics.tp) },
  { header: 'FP', render: (row) => count(row.metrics.fp) },
  { header: 'FN', render: (row) => count(row.metrics.fn) },
  { header: 'Precision', render: (row) => fmt(row.metrics.precision) },
  { header: 'Recall', render: (row) => fmt(row.metrics.recall) },
  { header: 'F1', render: (row) => <span className="font-semibold">{fmt(row.metrics.f1)}</span> },
  {
    header: 'FP on another label',
    render: (row) =>
      row.metrics.fp_exact_span_other_label === undefined ? '—' : count(row.metrics.fp_exact_span_other_label),
  },
]

export default function NerSection({ rows, note }: { rows: EvaluationRow[]; note?: string }) {
  const [mapping, setMapping] = useState<Mapping>('broad')

  const parsed = useMemo<NerRow[]>(
    () =>
      rows
        .filter((row) => row.details.kind === 'ner')
        .map((row) => {
          const details = row.details as unknown as NerDetails
          return {
            id: row.id,
            type: details.entity_type,
            mapping: details.mapping,
            metrics: row.metrics as unknown as NerMetrics,
            details,
            resultFile: row.result_file,
            sha: row.result_sha256,
          }
        }),
    [rows],
  )

  const forMapping = (which: Mapping) =>
    TYPE_ORDER.flatMap((type) => parsed.filter((row) => row.mapping === which && row.type === type))

  const chartData = forMapping(mapping)
    .filter((row) => row.type !== 'ALL')
    .map((row) => ({
      type: TYPE_LABELS[row.type],
      Precision: row.metrics.precision,
      Recall: row.metrics.recall,
      F1: row.metrics.f1,
    }))

  const first = parsed[0]
  const labelMap = forMapping(mapping)[0]?.details.label_mapping

  if (!first) {
    return (
      <Card>
        <p className="text-sm text-fg-muted">No NER results are stored for this dataset.</p>
      </Card>
    )
  }

  return (
    <div className="space-y-6">
      {note && (
        <p role="note" className="rounded-lg bg-ink-900 p-3 text-sm text-fg-muted">
          {note}
        </p>
      )}

      <Card className="space-y-2">
        <h3 className="text-sm font-semibold">What was measured</h3>
        <p className="text-sm text-fg">
          How well the app&rsquo;s own spaCy extractor ({first.details.model}) finds people, places and
          organisations in {first.details.sentences.toLocaleString()} Few-NERD test sentences, compared with
          the human labels. A suggestion counts only if the exact words and the type both match.
        </p>
      </Card>

      {(['strict', 'broad'] as const).map((which) => (
        <Card key={which} className="space-y-3">
          <h3 className="text-sm font-semibold">{MAPPING_LABELS[which]}</h3>
          <DataTable
            caption={`NER results, ${which} mapping`}
            columns={columns}
            rows={forMapping(which)}
            rowKey={(row) => row.id}
          />
        </Card>
      ))}

      <Card className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <h3 className="text-sm font-semibold">Precision, recall and F1 by type</h3>
          <div className="space-y-1.5">
            <label htmlFor="ner-mapping" className="block text-sm font-medium">
              Mapping
            </label>
            <select
              id="ner-mapping"
              value={mapping}
              onChange={(event) => setMapping(event.target.value as Mapping)}
              className="rounded-lg border border-line bg-ink-900 px-3 py-2 text-sm text-fg focus:outline-2 focus:outline-cyan-accent"
            >
              <option value="broad">Broad</option>
              <option value="strict">Strict</option>
            </select>
          </div>
        </div>
        <div className="h-72 w-full" role="img" aria-label="Bar chart of precision, recall and F1 for each entity type">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
              <CartesianGrid stroke="#233152" strokeDasharray="3 3" />
              <XAxis dataKey="type" stroke="#93a0bd" />
              <YAxis domain={[0, 1]} stroke="#93a0bd" tickFormatter={(value: number) => value.toFixed(1)} />
              <Tooltip
                contentStyle={{ background: '#101a30', border: '1px solid #233152', color: '#e6ebf5' }}
                formatter={(value) => (typeof value === 'number' ? value.toFixed(4) : String(value))}
              />
              <Legend />
              <Bar dataKey="Precision" fill="#22d3ee" />
              <Bar dataKey="Recall" fill="#818cf8" />
              <Bar dataKey="F1" fill="#fbbf24" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>

      <Card className="space-y-3">
        <h3 className="text-sm font-semibold">Limits of this measurement</h3>
        <ul className="list-disc space-y-1 pl-5 text-sm text-fg">
          {LIMITS.map((limit) => (
            <li key={limit}>{limit}</li>
          ))}
        </ul>
      </Card>

      <Card className="space-y-3">
        <h3 className="text-sm font-semibold">Where these numbers come from</h3>
        <dl className="grid gap-4 text-sm sm:grid-cols-2">
          <div>
            <dt className="text-fg-muted">Result file</dt>
            <dd className="mt-1 break-all font-mono text-xs">{first.resultFile}</dd>
            <dd className="mt-1 break-all font-mono text-xs text-fg-muted" title={first.sha}>
              SHA-256 {first.sha.slice(0, 16)}…
            </dd>
          </div>
          <div>
            <dt className="text-fg-muted">Label mapping ({mapping})</dt>
            <dd className="mt-1 text-xs">
              {labelMap
                ? Object.entries(labelMap)
                    .map(([label, type]) => `${label} → ${type}`)
                    .join(', ')
                : '—'}
            </dd>
            <dd className="mt-1 text-xs text-fg-muted">Span matching: {first.details.span_match}</dd>
          </div>
        </dl>
      </Card>
    </div>
  )
}
