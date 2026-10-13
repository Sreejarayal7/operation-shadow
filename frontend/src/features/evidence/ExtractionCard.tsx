import { useMemo } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { RefreshCw } from 'lucide-react'
import Button from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import DataTable from '../../components/ui/DataTable'
import type { Column } from '../../components/ui/DataTable'
import { Skeleton } from '../../components/ui/Feedback'
import { useToast } from '../../components/ui/Toast'
import { errorMessage } from '../../lib/api'
import { ENTITY_TYPE_LABELS, fetchMentions, reprocessEvidence } from '../../lib/evidence'
import type { EntityType, EvidenceItem, Mention } from '../../lib/evidence'

const TYPE_STYLES: Record<EntityType, string> = {
  PERSON: 'bg-indigo-accent/25 border-indigo-accent',
  LOCATION: 'bg-cyan-accent/20 border-cyan-accent',
  ORG: 'bg-warn/20 border-warn',
  PHONE: 'bg-ok/20 border-ok',
  VEHICLE: 'bg-bad/20 border-bad',
}

const EXTRACTOR_LABELS: Record<Mention['extractor'], string> = {
  spacy: 'spaCy model',
  rule: 'Pattern rule',
  structured: 'Form field',
}

interface Segment {
  text: string
  mention: Mention | null
}

/** Split the text into plain and highlighted parts. */
function buildSegments(text: string, mentions: Mention[]): Segment[] {
  // The backend counts characters (code points). JavaScript string indexes count UTF-16
  // units, so we work on an array of code points to keep the highlights in the right place.
  const chars = Array.from(text)
  const placed = mentions
    .filter((m) => m.start_char !== null && m.end_char !== null)
    .sort((a, b) => (a.start_char as number) - (b.start_char as number))

  const segments: Segment[] = []
  let cursor = 0
  for (const mention of placed) {
    const start = mention.start_char as number
    const end = mention.end_char as number
    // Skip anything that overlaps an earlier highlight or points outside the text.
    if (start < cursor || end <= start || end > chars.length) continue
    if (start > cursor) segments.push({ text: chars.slice(cursor, start).join(''), mention: null })
    segments.push({ text: chars.slice(start, end).join(''), mention })
    cursor = end
  }
  if (cursor < chars.length) segments.push({ text: chars.slice(cursor).join(''), mention: null })
  return segments
}

function Legend() {
  return (
    <ul className="flex flex-wrap gap-2" aria-label="Entity colours">
      {(Object.keys(ENTITY_TYPE_LABELS) as EntityType[]).map((type) => (
        <li
          key={type}
          className={`rounded border-b-2 px-2 py-0.5 text-xs text-fg ${TYPE_STYLES[type]}`}
        >
          {ENTITY_TYPE_LABELS[type]}
        </li>
      ))}
    </ul>
  )
}

function HighlightedText({ text, mentions }: { text: string; mentions: Mention[] }) {
  const segments = useMemo(() => buildSegments(text, mentions), [text, mentions])
  return (
    <p className="whitespace-pre-wrap break-words text-sm leading-7 text-fg">
      {segments.map((segment, index) =>
        segment.mention ? (
          <mark
            key={index}
            title={`${ENTITY_TYPE_LABELS[segment.mention.entity_type]}: ${segment.mention.normalized_value}`}
            className={`rounded border-b-2 px-0.5 text-fg ${TYPE_STYLES[segment.mention.entity_type]}`}
          >
            {segment.text}
            <span className="sr-only"> ({ENTITY_TYPE_LABELS[segment.mention.entity_type]})</span>
          </mark>
        ) : (
          <span key={index}>{segment.text}</span>
        ),
      )}
    </p>
  )
}

const columns: Column<Mention>[] = [
  {
    header: 'Type',
    render: (m) => (
      <span className={`rounded border-b-2 px-1.5 py-0.5 text-xs text-fg ${TYPE_STYLES[m.entity_type]}`}>
        {ENTITY_TYPE_LABELS[m.entity_type]}
      </span>
    ),
  },
  { header: 'As written', render: (m) => <span className="break-words">{m.surface_text}</span> },
  {
    header: 'Normalised',
    render: (m) => <span className="break-all font-mono text-xs">{m.normalized_value}</span>,
  },
  { header: 'Found by', render: (m) => EXTRACTOR_LABELS[m.extractor] },
  {
    header: 'Position',
    render: (m) =>
      m.start_char === null ? (
        <span className="text-fg-muted">Form field</span>
      ) : (
        `${m.start_char}–${m.end_char}`
      ),
  },
]

interface ExtractionCardProps {
  evidence: EvidenceItem
  canProcess: boolean
}

export default function ExtractionCard({ evidence, canProcess }: ExtractionCardProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const isTextType =
    evidence.evidence_type === 'incident_report' || evidence.evidence_type === 'witness_statement'

  const mentionsQuery = useQuery({
    queryKey: ['mentions', evidence.case_id, evidence.id, evidence.status],
    queryFn: () => fetchMentions(evidence.case_id, evidence.id),
    enabled: evidence.status === 'processed',
    staleTime: 0, // results change when an item is processed again
  })

  const reprocess = useMutation({
    mutationFn: () => reprocessEvidence(evidence.case_id, evidence.id),
    onSuccess: (updated) => {
      queryClient.setQueryData(['evidence-item', evidence.case_id, evidence.id], updated)
      void queryClient.invalidateQueries({ queryKey: ['evidence', evidence.case_id] })
      void queryClient.invalidateQueries({ queryKey: ['mentions', evidence.case_id, evidence.id] })
      notify('success', 'Queued for processing again.')
    },
    onError: (error) => notify('error', errorMessage(error, 'Could not start processing.')),
  })

  const waiting = evidence.status === 'queued' || evidence.status === 'processing'
  const mentions = mentionsQuery.data?.items ?? []

  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold">Evidence text and detected entities</h2>
          <p className="mt-1 max-w-xl text-xs text-fg-muted">
            Entities are found automatically and can be missed or mislabelled. They are suggestions
            for you to review, not confirmed facts.
          </p>
        </div>
        {canProcess && (
          <Button
            variant="secondary"
            disabled={evidence.status === 'processing'}
            loading={reprocess.isPending}
            onClick={() => reprocess.mutate()}
          >
            <RefreshCw className="h-4 w-4" aria-hidden="true" />
            Process again
          </Button>
        )}
      </div>

      {waiting && (
        <p role="status" className="mt-4 rounded-lg bg-ink-900 p-3 text-sm text-warn">
          {evidence.status === 'queued'
            ? 'Waiting to be processed. This page updates by itself.'
            : 'Finding entities… this page updates by itself.'}
        </p>
      )}

      {evidence.status === 'failed' && (
        <p role="alert" className="mt-4 rounded-lg bg-ink-900 p-3 text-sm text-bad">
          Processing failed: {evidence.processing_error ?? 'unknown error'}
          {canProcess && ' Use "Process again" to retry.'}
        </p>
      )}

      {!isTextType && (
        <p className="mt-4 text-xs text-fg-muted">
          This text is built from the sighting details, so it cannot be edited directly.
        </p>
      )}

      <div className="mt-4 space-y-4">
        {evidence.status === 'processed' && mentionsQuery.isPending ? (
          <div className="space-y-2" aria-busy="true">
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-5/6" />
          </div>
        ) : (
          <>
            {mentions.length > 0 && <Legend />}
            <HighlightedText text={evidence.raw_text} mentions={mentions} />
          </>
        )}

        {evidence.status === 'processed' && mentionsQuery.isError && (
          <div role="alert" className="flex items-center justify-between gap-4">
            <p className="text-sm text-bad">
              {errorMessage(mentionsQuery.error, 'Could not load the detected entities.')}
            </p>
            <Button variant="secondary" onClick={() => void mentionsQuery.refetch()}>
              Try again
            </Button>
          </div>
        )}

        {evidence.status === 'processed' && mentionsQuery.isSuccess && (
          <>
            {mentions.length === 0 && (
              <p role="status" className="rounded-lg bg-ink-900 p-3 text-sm text-fg-muted">
                No entities were found. This does not mean the text has none, because the
                automatic extraction can miss things.
              </p>
            )}
            {mentions.length > 0 && (
              <DataTable
                caption="Detected entities"
                columns={columns}
                rows={mentions}
                rowKey={(m) => m.id}
              />
            )}
          </>
        )}
      </div>
    </Card>
  )
}