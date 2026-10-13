import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { Card } from '../../components/ui/Card'
import { Skeleton } from '../../components/ui/Feedback'
import Button from '../../components/ui/Button'
import { errorMessage } from '../../lib/api'
import { fetchCandidate } from '../../lib/candidates'
import type {
  AttributeComparison,
  CandidateStatus,
  DiffSegment,
  EntitySummary,
  SourceMention,
} from '../../lib/candidates'
import { ENTITY_TYPE_LABELS } from '../../lib/evidence'
import { formatDateTime } from '../../lib/format'

const percent = (value: number) => `${Math.round(value * 100)}%`

const ATTRIBUTE_LABELS: Record<string, string> = {
  name: 'Name',
  number: 'Number',
  plate: 'Plate',
  date_of_birth: 'Date of birth',
  postcode: 'Postcode',
  suburb: 'Suburb',
}

const EXTRACTOR_LABELS = { spacy: 'spaCy model', rule: 'Pattern rule', structured: 'Form field' }

const STATUS_STYLES: Record<CandidateStatus, string> = {
  pending: 'bg-warn/15 text-warn',
  accepted: 'bg-ok/15 text-ok',
  rejected: 'bg-bad/15 text-bad',
}

export function CandidateStatusBadge({ status }: { status: CandidateStatus }) {
  return (
    <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium capitalize ${STATUS_STYLES[status]}`}>
      {status}
    </span>
  )
}

function DiffText({ segments, side }: { segments: DiffSegment[]; side: 'a' | 'b' }) {
  return (
    <span className="break-all font-mono text-sm">
      {segments.map((segment, index) => {
        const text = side === 'a' ? segment.a : segment.b
        if (!text) return null
        if (segment.op === 'equal') return <span key={index}>{text}</span>
        return (
          <mark
            key={index}
            className={`rounded px-0.5 text-fg ${side === 'a' ? 'bg-bad/30' : 'bg-ok/30'}`}
          >
            {text}
          </mark>
        )
      })}
    </span>
  )
}

function EntityCard({ label, entity }: { label: string; entity: EntitySummary }) {
  return (
    <div className="rounded-xl border border-line p-4">
      <p className="text-xs uppercase tracking-wider text-fg-muted">{label}</p>
      <p className="mt-2 break-words text-base font-medium text-fg">{entity.canonical_value}</p>
      <dl className="mt-3 space-y-1 text-xs text-fg-muted">
        <div className="flex gap-2">
          <dt>Normalised:</dt>
          <dd className="break-all font-mono text-fg">{entity.normalized_value}</dd>
        </div>
        <div className="flex gap-2">
          <dt>Mentioned:</dt>
          <dd className="text-fg">
            {entity.mention_count} time{entity.mention_count === 1 ? '' : 's'}
          </dd>
        </div>
      </dl>
    </div>
  )
}

function AttributeCard({ attribute }: { attribute: AttributeComparison }) {
  return (
    <div className="rounded-xl border border-line p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h4 className="text-sm font-semibold">{ATTRIBUTE_LABELS[attribute.name] ?? attribute.name}</h4>
        <p className="text-xs text-fg-muted">
          {percent(attribute.similarity)} similar · makes up {percent(attribute.effective_weight)} of the score
        </p>
      </div>
      <dl className="mt-3 grid gap-3 sm:grid-cols-2">
        <div>
          <dt className="text-xs text-fg-muted">Record A</dt>
          <dd className="mt-0.5">
            <DiffText segments={attribute.diff} side="a" />
          </dd>
        </div>
        <div>
          <dt className="text-xs text-fg-muted">Record B</dt>
          <dd className="mt-0.5">
            <DiffText segments={attribute.diff} side="b" />
          </dd>
        </div>
      </dl>
      <ul className="mt-3 space-y-1 text-xs text-fg-muted">
        {attribute.measures.map((measure) => (
          <li key={measure.name}>
            <span className={measure.used ? 'font-medium text-fg' : ''}>
              {measure.label}: {percent(measure.similarity)}
            </span>
            {measure.used && ' (used for the score)'} · {measure.detail}
          </li>
        ))}
      </ul>
      {attribute.note && <p className="mt-2 text-xs text-warn">{attribute.note}</p>}
    </div>
  )
}

function Sources({ caseId, label, sources }: { caseId: string; label: string; sources: SourceMention[] }) {
  return (
    <div>
      <h4 className="text-sm font-semibold">{label}</h4>
      {sources.length === 0 ? (
        <p className="mt-2 text-xs text-fg-muted">No evidence mentions this entity any more.</p>
      ) : (
        <ul className="mt-2 space-y-2 text-sm">
          {sources.map((source, index) => (
            <li key={`${source.evidence_id}-${index}`} className="rounded-lg bg-ink-900 p-3">
              <Link
                to={`/cases/${caseId}/evidence/${source.evidence_id}`}
                className="font-medium text-cyan-accent hover:underline"
              >
                {source.evidence_title}
              </Link>
              <p className="mt-1 break-words text-fg">&ldquo;{source.surface_text}&rdquo;</p>
              <p className="text-xs text-fg-muted">Found by: {EXTRACTOR_LABELS[source.extractor]}</p>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

interface CandidateDetailPanelProps {
  caseId: string
  candidateId: string
}

export default function CandidateDetailPanel({ caseId, candidateId }: CandidateDetailPanelProps) {
  const query = useQuery({
    queryKey: ['candidate', caseId, candidateId],
    queryFn: () => fetchCandidate(caseId, candidateId),
  })

  if (query.isPending) {
    return (
      <Card aria-busy="true" className="space-y-4">
        <Skeleton className="h-8 w-1/2" />
        <Skeleton className="h-32 w-full" />
        <Skeleton className="h-32 w-full" />
      </Card>
    )
  }

  if (query.isError) {
    return (
      <Card role="alert" className="flex items-center justify-between gap-4">
        <p className="text-sm text-bad">{errorMessage(query.error, 'Could not load this suggestion.')}</p>
        <Button variant="secondary" onClick={() => void query.refetch()}>
          Try again
        </Button>
      </Card>
    )
  }

  const candidate = query.data
  const explanation = candidate.explanation

  return (
    <Card className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="text-lg font-semibold">{ENTITY_TYPE_LABELS[candidate.entity_type]} suggestion</h2>
            <CandidateStatusBadge status={candidate.status} />
          </div>
          <p className="mt-1 text-xs text-fg-muted">
            Settings version {candidate.config_version} · review threshold {percent(explanation.threshold)}
          </p>
        </div>
        <div className="text-right">
          <p className="text-3xl font-semibold">{percent(candidate.similarity_score)}</p>
          <p className="text-xs text-fg-muted">string similarity</p>
        </div>
      </div>

      <p role="note" className="rounded-lg bg-ink-900 p-3 text-xs text-fg-muted">
        {explanation.score_meaning}
      </p>

      <div className="grid gap-4 sm:grid-cols-2">
        <EntityCard label="Record A" entity={candidate.entity_a} />
        <EntityCard label="Record B" entity={candidate.entity_b} />
      </div>

      <section>
        <h3 className="text-sm font-semibold">What matches and what differs</h3>
        <p className="mt-1 text-xs text-fg-muted">
          <mark className="rounded bg-bad/30 px-1 text-fg">Red</mark> marks text only in A,{' '}
          <mark className="rounded bg-ok/30 px-1 text-fg">green</mark> marks text only in B.
        </p>
        <div className="mt-3 space-y-3">
          {explanation.attributes.map((attribute) => (
            <AttributeCard key={attribute.name} attribute={attribute} />
          ))}
        </div>
        {explanation.missing.length > 0 && (
          <p className="mt-3 text-xs text-fg-muted">
            Not compared (missing on one or both records):{' '}
            {explanation.missing.map((item) => ATTRIBUTE_LABELS[item.name] ?? item.name).join(', ')}.
            They did not raise or lower the score.
          </p>
        )}
      </section>

      <section>
        <h3 className="text-sm font-semibold">In plain English</h3>
        <p className="mt-2 text-sm leading-6 text-fg">{explanation.summary}</p>
      </section>

      <section>
        <h3 className="text-sm font-semibold">Where each record comes from</h3>
        <div className="mt-3 grid gap-4 sm:grid-cols-2">
          <Sources caseId={caseId} label="Record A" sources={candidate.sources_a} />
          <Sources caseId={caseId} label="Record B" sources={candidate.sources_b} />
        </div>
      </section>

      <details className="text-xs text-fg-muted">
        <summary className="cursor-pointer text-sm font-medium text-fg">Settings used for this score</summary>
        <pre className="mt-2 max-h-64 overflow-auto rounded-lg bg-ink-900 p-3 text-xs text-fg">
          {JSON.stringify(explanation.settings, null, 2)}
        </pre>
      </details>

      {candidate.status !== 'pending' && candidate.decided_at && (
        <p className="text-xs text-fg-muted">Decided on {formatDateTime(candidate.decided_at)}.</p>
      )}
    </Card>
  )
}