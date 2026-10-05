import { EVIDENCE_TYPE_LABELS } from '../../lib/evidence'
import type { EvidenceStatus, EvidenceType, TimeCertainty } from '../../lib/evidence'
import { formatDateTime } from '../../lib/format'

const STATUS_STYLES: Record<EvidenceStatus, string> = {
  queued: 'bg-warn/15 text-warn',
  processing: 'bg-cyan-accent/15 text-cyan-accent',
  processed: 'bg-ok/15 text-ok',
  failed: 'bg-bad/15 text-bad',
}

const STATUS_LABELS: Record<EvidenceStatus, string> = {
  queued: 'Queued',
  processing: 'Processing',
  processed: 'Processed',
  failed: 'Failed',
}

export function EvidenceStatusBadge({ status }: { status: EvidenceStatus }) {
  return (
    <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${STATUS_STYLES[status]}`}>
      {STATUS_LABELS[status]}
    </span>
  )
}

export function EvidenceTypeLabel({ type }: { type: EvidenceType }) {
  return <span>{EVIDENCE_TYPE_LABELS[type]}</span>
}

/** Shows the event time, and makes missing or uncertain times obvious. */
export function EventTime({ time, certainty }: { time: string | null; certainty: TimeCertainty }) {
  if (!time) {
    return <span className="italic text-fg-muted">Time unknown</span>
  }
  return (
    <span>
      {certainty === 'approximate' && <span aria-hidden="true">~ </span>}
      {formatDateTime(time)}
      {certainty === 'approximate' && (
        <span className="ml-2 rounded bg-ink-700 px-1.5 py-0.5 text-xs text-fg-muted">approx.</span>
      )}
    </span>
  )
}