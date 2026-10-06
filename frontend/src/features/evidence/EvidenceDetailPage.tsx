import { useState } from 'react'
import type { FormEvent } from 'react'
import axios from 'axios'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, FileX, Trash2 } from 'lucide-react'
import Button from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import Dialog from '../../components/ui/Dialog'
import { EmptyState, Skeleton } from '../../components/ui/Feedback'
import Input from '../../components/ui/Input'
import { useToast } from '../../components/ui/Toast'
import { errorMessage } from '../../lib/api'
import { fetchCase } from '../../lib/cases'
import { deleteEvidence, fetchEvidence, updateEvidence } from '../../lib/evidence'
import type { EvidenceChanges, EvidenceItem } from '../../lib/evidence'
import { formatDateTime } from '../../lib/format'
import { EventTime, EvidenceStatusBadge, EvidenceTypeLabel } from './EvidenceBadges'

const FIELD_CLASS =
  'w-full rounded-lg border border-line bg-ink-900 px-3 py-2 text-sm text-fg focus:outline-2 focus:outline-cyan-accent'

const META_LABELS: Record<string, string> = {
  vehicle_plate: 'Vehicle plate',
  vehicle_description: 'Vehicle description',
  notes: 'Notes',
  file_type: 'File type',
  file_size: 'File size',
  sha256: 'File fingerprint (SHA-256)',
}

function formatMeta(key: string, value: string | number): string {
  if (key === 'file_size' && typeof value === 'number') return `${(value / 1024).toFixed(1)} KB`
  if (key === 'sha256' && typeof value === 'string') return `${value.slice(0, 16)}…`
  return String(value)
}

/** ISO time -> the value format an <input type="datetime-local"> expects (local time). */
function toLocalInput(iso: string | null): string {
  if (!iso) return ''
  const date = new Date(iso)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

function DetailsCard({ evidence }: { evidence: EvidenceItem }) {
  const rows: { label: string; value: React.ReactNode }[] = [
    { label: 'Type', value: <EvidenceTypeLabel type={evidence.evidence_type} /> },
    { label: 'Status', value: <EvidenceStatusBadge status={evidence.status} /> },
    {
      label: 'Source',
      value:
        evidence.source === 'upload' && evidence.original_filename
          ? `Uploaded file: ${evidence.original_filename}`
          : evidence.source === 'manual'
            ? 'Entered manually'
            : evidence.source,
    },
    {
      label: 'Event time',
      value: <EventTime time={evidence.event_time} certainty={evidence.time_certainty} />,
    },
    { label: 'Location', value: evidence.location_text ?? <span className="italic text-fg-muted">Not recorded</span> },
    { label: 'Added', value: formatDateTime(evidence.created_at) },
    { label: 'Last changed', value: formatDateTime(evidence.updated_at) },
    ...Object.entries(evidence.meta).map(([key, value]) => ({
      label: META_LABELS[key] ?? key,
      value: formatMeta(key, value),
    })),
  ]

  return (
    <Card>
      <h2 className="text-base font-semibold">Details</h2>
      {evidence.status === 'failed' && (
        <p role="alert" className="mt-3 rounded-lg bg-ink-900 p-3 text-sm text-bad">
          Processing failed: {evidence.processing_error ?? 'unknown error'}
        </p>
      )}
      <dl className="mt-4 grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
        {rows.map((row) => (
          <div key={row.label}>
            <dt className="text-fg-muted">{row.label}</dt>
            <dd className="mt-0.5 break-words text-fg">{row.value}</dd>
          </div>
        ))}
      </dl>
    </Card>
  )
}

function ReadOnlyText({ evidence, label }: { evidence: EvidenceItem; label: string }) {
  return (
    <Card>
      <h2 className="text-base font-semibold">{label}</h2>
      <p className="mt-3 whitespace-pre-wrap break-words text-sm text-fg">{evidence.raw_text}</p>
    </Card>
  )
}

function EditForm({ evidence }: { evidence: EvidenceItem }) {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const isTextType =
    evidence.evidence_type === 'incident_report' || evidence.evidence_type === 'witness_statement'
  const requiresLocation = evidence.evidence_type === 'location_sighting'

  const [title, setTitle] = useState(evidence.title)
  const [text, setText] = useState(evidence.raw_text)
  const [location, setLocation] = useState(evidence.location_text ?? '')
  const [timeValue, setTimeValue] = useState(toLocalInput(evidence.event_time))
  const [certainty, setCertainty] = useState<'approximate' | 'exact'>(
    evidence.time_certainty === 'exact' ? 'exact' : 'approximate',
  )
  const [errors, setErrors] = useState<Record<string, string>>({})

  // Only the fields the user actually changed are sent.
  function buildChanges(): EvidenceChanges {
    const changes: EvidenceChanges = {}
    if (title.trim() !== evidence.title) changes.title = title.trim()
    if (isTextType && text.trim() !== evidence.raw_text) changes.raw_text = text.trim()
    if (location.trim() !== (evidence.location_text ?? '')) {
      changes.location_text = location.trim() || null
    }
    if (timeValue !== toLocalInput(evidence.event_time)) {
      changes.event_time = timeValue ? new Date(timeValue).toISOString() : null
      if (timeValue) changes.time_certainty = certainty
    } else if (timeValue && certainty !== evidence.time_certainty) {
      changes.time_certainty = certainty
    }
    return changes
  }

  const changed = Object.keys(buildChanges()).length > 0

  const mutation = useMutation({
    mutationFn: (changes: EvidenceChanges) => updateEvidence(evidence.case_id, evidence.id, changes),
    onSuccess: (updated, changes) => {
      queryClient.setQueryData(['evidence-item', evidence.case_id, evidence.id], updated)
      void queryClient.invalidateQueries({ queryKey: ['evidence', evidence.case_id] })
      const requeued = 'raw_text' in changes || 'location_text' in changes
      notify(
        'success',
        requeued ? 'Saved. The item is queued for processing again.' : 'Changes saved.',
      )
    },
    onError: (error) => notify('error', errorMessage(error, 'Could not save changes.')),
  })

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    const found: Record<string, string> = {}
    if (title.trim().length < 3) found.title = 'Title must be at least 3 characters.'
    if (isTextType && text.trim().length < 10) found.text = 'Enter at least 10 characters of text.'
    if (requiresLocation && !location.trim()) found.location = 'A location is required.'
    setErrors(found)
    if (Object.keys(found).length === 0) mutation.mutate(buildChanges())
  }

  return (
    <Card>
      <h2 className="text-base font-semibold">Edit evidence</h2>
      <form onSubmit={handleSubmit} noValidate className="mt-4 space-y-4">
        <Input
          label="Title"
          value={title}
          maxLength={300}
          onChange={(event) => setTitle(event.target.value)}
          error={errors.title}
        />

        {isTextType && (
          <div className="space-y-1.5">
            <label htmlFor="edit-text" className="block text-sm font-medium text-fg">
              Text
            </label>
            <textarea
              id="edit-text"
              rows={8}
              maxLength={50000}
              value={text}
              onChange={(event) => setText(event.target.value)}
              aria-invalid={errors.text ? true : undefined}
              className={FIELD_CLASS}
            />
            {errors.text && (
              <p role="alert" className="text-xs text-bad">
                {errors.text}
              </p>
            )}
            {evidence.source === 'upload' && (
              <p className="text-xs text-fg-muted">
                The uploaded file is kept as received. Edits change only the extracted text.
              </p>
            )}
          </div>
        )}

        <Input
          label={requiresLocation ? 'Location' : 'Location (optional)'}
          value={location}
          maxLength={300}
          onChange={(event) => setLocation(event.target.value)}
          error={errors.location}
        />

        <Input
          label="When it happened (optional)"
          type="datetime-local"
          value={timeValue}
          onChange={(event) => setTimeValue(event.target.value)}
        />
        {timeValue && (
          <div className="space-y-1.5">
            <label htmlFor="edit-certainty" className="block text-sm font-medium text-fg">
              How sure is this time?
            </label>
            <select
              id="edit-certainty"
              value={certainty}
              onChange={(event) => setCertainty(event.target.value as 'approximate' | 'exact')}
              className={FIELD_CLASS}
            >
              <option value="approximate">Approximate</option>
              <option value="exact">Exact</option>
            </select>
          </div>
        )}

        <Button type="submit" disabled={!changed} loading={mutation.isPending}>
          Save changes
        </Button>
      </form>
    </Card>
  )
}

export default function EvidenceDetailPage() {
  const { caseId = '', evidenceId = '' } = useParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const [deleteOpen, setDeleteOpen] = useState(false)

  const caseQuery = useQuery({
    queryKey: ['case', caseId],
    queryFn: () => fetchCase(caseId),
    enabled: caseId !== '',
  })

  const evidenceQuery = useQuery({
    queryKey: ['evidence-item', caseId, evidenceId],
    queryFn: () => fetchEvidence(caseId, evidenceId),
    enabled: caseQuery.isSuccess && evidenceId !== '',
  })

  const deleteMutation = useMutation({
    mutationFn: () => deleteEvidence(caseId, evidenceId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['evidence', caseId] })
      notify('success', 'Evidence deleted.')
      navigate(`/cases/${caseId}/evidence`)
    },
    onError: (error) => {
      notify('error', errorMessage(error, 'Could not delete the evidence.'))
      setDeleteOpen(false)
    },
  })

  const isMissing = (error: unknown) =>
    axios.isAxiosError(error) && [404, 422].includes(error.response?.status ?? 0)
  const notFound = isMissing(caseQuery.error) || isMissing(evidenceQuery.error)
  const otherError =
    (caseQuery.isError && !isMissing(caseQuery.error)) ||
    (evidenceQuery.isError && !isMissing(evidenceQuery.error))

  const parentCase = caseQuery.data
  const evidence = evidenceQuery.data
  const canEdit = parentCase !== undefined && parentCase.my_role !== 'viewer' && parentCase.status === 'active'
  const canDelete = parentCase !== undefined && parentCase.my_role === 'owner' && parentCase.status === 'active'
  const isTextType =
    evidence?.evidence_type === 'incident_report' || evidence?.evidence_type === 'witness_statement'

  return (
    <div className="space-y-6">
      <Link
        to={`/cases/${caseId}/evidence`}
        className="inline-flex items-center gap-2 text-sm text-fg-muted hover:text-fg"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        All evidence
      </Link>

      {(caseQuery.isPending || (caseQuery.isSuccess && evidenceQuery.isPending)) && !notFound && (
        <div className="space-y-4" aria-busy="true">
          <Skeleton className="h-8 w-1/2" />
          <Skeleton className="h-40 w-full" />
          <Skeleton className="h-40 w-full" />
        </div>
      )}

      {notFound && (
        <EmptyState
          icon={FileX}
          title="Evidence not found"
          description="It may have been deleted, or you may not have access to it."
          action={
            <Link
              to={`/cases/${caseId}/evidence`}
              className="text-sm font-medium text-cyan-accent hover:underline"
            >
              Back to evidence
            </Link>
          }
        />
      )}

      {otherError && !notFound && (
        <Card role="alert" className="flex items-center justify-between gap-4">
          <p className="text-sm text-bad">Could not load this evidence.</p>
          <Button
            variant="secondary"
            onClick={() => {
              void caseQuery.refetch()
              void evidenceQuery.refetch()
            }}
          >
            Try again
          </Button>
        </Card>
      )}

      {parentCase && evidence && (
        <>
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <h1 className="text-2xl font-semibold">{evidence.title}</h1>
              <p className="mt-1 text-sm text-fg-muted">
                {parentCase.title} · <span className="font-mono">{parentCase.case_code}</span>
              </p>
              {parentCase.status === 'archived' && (
                <p role="status" className="mt-3 rounded-lg bg-ink-900 p-3 text-sm text-warn">
                  This case is archived. Evidence is read-only.
                </p>
              )}
              {parentCase.my_role === 'viewer' && (
                <p className="mt-3 text-xs text-fg-muted">You have view-only access to this case.</p>
              )}
            </div>
            {canDelete && (
              <Button variant="secondary" onClick={() => setDeleteOpen(true)}>
                <Trash2 className="h-4 w-4" aria-hidden="true" />
                Delete
              </Button>
            )}
          </div>

          <DetailsCard evidence={evidence} />

          {canEdit && isTextType ? null : (
            <ReadOnlyText
              evidence={evidence}
              label={isTextType ? 'Text' : 'Text used for analysis'}
            />
          )}
          {!isTextType && (
            <p className="text-xs text-fg-muted">
              This text is built from the sighting details, so it cannot be edited directly.
            </p>
          )}

          {canEdit && <EditForm key={evidence.updated_at} evidence={evidence} />}

          <Dialog
            open={deleteOpen}
            onClose={() => setDeleteOpen(false)}
            title="Delete this evidence?"
            description="This cannot be undone. The deletion is recorded in the audit log, without the evidence text."
            footer={
              <>
                <Button variant="ghost" onClick={() => setDeleteOpen(false)}>
                  Cancel
                </Button>
                <Button loading={deleteMutation.isPending} onClick={() => deleteMutation.mutate()}>
                  Delete
                </Button>
              </>
            }
          >
            <p className="text-sm text-fg-muted">{evidence.title}</p>
          </Dialog>
        </>
      )}
    </div>
  )
}