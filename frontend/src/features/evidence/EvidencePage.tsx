import { useState } from 'react'
import axios from 'axios'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, ChevronLeft, ChevronRight, FolderX, Plus } from 'lucide-react'
import Button from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import DataTable from '../../components/ui/DataTable'
import type { Column } from '../../components/ui/DataTable'
import { EmptyState, Skeleton } from '../../components/ui/Feedback'
import Input from '../../components/ui/Input'
import { errorMessage } from '../../lib/api'
import { fetchCase } from '../../lib/cases'
import { EVIDENCE_TYPE_LABELS, fetchEvidenceList } from '../../lib/evidence'
import type { EvidenceItem, EvidenceStatus, EvidenceType } from '../../lib/evidence'
import { formatDate } from '../../lib/format'
import { useDebouncedValue } from '../../lib/useDebouncedValue'
import { StatusBadge } from '../cases/CasesPage'
import AddEvidenceDialog from './AddEvidenceDialog'
import { EventTime, EvidenceStatusBadge, EvidenceTypeLabel } from './EvidenceBadges'

const PAGE_SIZE = 10

const columns: Column<EvidenceItem>[] = [
  {
    header: 'Evidence',
    render: (row) => (
      <div>
        <Link
          to={`/cases/${row.case_id}/evidence/${row.id}`}
          className="font-medium text-fg hover:text-cyan-accent hover:underline"
        >
          {row.title}
        </Link>
        <p className="text-xs text-fg-muted">
          {row.source === 'upload' && row.original_filename
            ? `Uploaded: ${row.original_filename}`
            : row.source === 'manual'
              ? 'Entered manually'
              : row.source}
        </p>
      </div>
    ),
  },
  { header: 'Type', render: (row) => <EvidenceTypeLabel type={row.evidence_type} /> },
  {
    header: 'Event time',
    render: (row) => <EventTime time={row.event_time} certainty={row.time_certainty} />,
  },
  { header: 'Status', render: (row) => <EvidenceStatusBadge status={row.status} /> },
  { header: 'Added', render: (row) => formatDate(row.created_at) },
]

export default function EvidencePage() {
  const { caseId = '' } = useParams()
  const [search, setSearch] = useState('')
  const [type, setType] = useState<'' | EvidenceType>('')
  const [status, setStatus] = useState<'' | EvidenceStatus>('')
  const [offset, setOffset] = useState(0)
  const [addOpen, setAddOpen] = useState(false)

  const debouncedSearch = useDebouncedValue(search.trim(), 300)

  const caseQuery = useQuery({
    queryKey: ['case', caseId],
    queryFn: () => fetchCase(caseId),
    enabled: caseId !== '',
  })

  const evidenceQuery = useQuery({
    queryKey: ['evidence', caseId, { q: debouncedSearch, type, status, offset }],
    queryFn: () =>
      fetchEvidenceList(caseId, {
        q: debouncedSearch,
        evidence_type: type || undefined,
        status: status || undefined,
        limit: PAGE_SIZE,
        offset,
      }),
    enabled: caseId !== '' && caseQuery.isSuccess,
    placeholderData: keepPreviousData,
    // Check again every 3 seconds while any item is waiting or being processed.
    refetchInterval: (query) =>
      query.state.data?.items.some((item) => item.status === 'queued' || item.status === 'processing')
        ? 3000
        : false,
  })

  const notFound =
    axios.isAxiosError(caseQuery.error) &&
    (caseQuery.error.response?.status === 404 || caseQuery.error.response?.status === 422)

  const item = caseQuery.data
  const canAdd = item !== undefined && item.my_role !== 'viewer' && item.status === 'active'
  const total = evidenceQuery.data?.total ?? 0
  const from = total === 0 ? 0 : offset + 1
  const to = Math.min(offset + PAGE_SIZE, total)
  const filtering = debouncedSearch !== '' || type !== '' || status !== ''

  return (
    <div className="space-y-6">
      <Link
        to={`/cases/${caseId}`}
        className="inline-flex items-center gap-2 text-sm text-fg-muted hover:text-fg"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        Back to case
      </Link>

      {caseQuery.isPending && (
        <div className="space-y-4" aria-busy="true">
          <Skeleton className="h-8 w-1/2" />
          <Skeleton className="h-40 w-full" />
        </div>
      )}

      {notFound && (
        <EmptyState
          icon={FolderX}
          title="Case not found"
          description="It may not exist, or you may not have access to it."
          action={
            <Link to="/cases" className="text-sm font-medium text-cyan-accent hover:underline">
              Back to cases
            </Link>
          }
        />
      )}

      {caseQuery.isError && !notFound && (
        <Card role="alert" className="flex items-center justify-between gap-4">
          <p className="text-sm text-bad">
            {errorMessage(caseQuery.error, 'Could not load this case.')}
          </p>
          <Button variant="secondary" onClick={() => void caseQuery.refetch()}>
            Try again
          </Button>
        </Card>
      )}

      {item && (
        <>
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <div className="flex flex-wrap items-center gap-3">
                <h1 className="text-2xl font-semibold">Evidence</h1>
                <StatusBadge status={item.status} />
              </div>
              <p className="mt-1 text-sm text-fg-muted">
                {item.title} · <span className="font-mono">{item.case_code}</span>
              </p>
              {item.status === 'archived' && (
                <p role="status" className="mt-3 rounded-lg bg-ink-900 p-3 text-sm text-warn">
                  This case is archived. Evidence is read-only.
                </p>
              )}
              {item.my_role === 'viewer' && (
                <p className="mt-3 text-xs text-fg-muted">You have view-only access to this case.</p>
              )}
            </div>
            {canAdd && (
              <Button onClick={() => setAddOpen(true)}>
                <Plus className="h-4 w-4" aria-hidden="true" />
                Add evidence
              </Button>
            )}
          </div>

          <div className="grid gap-4 sm:grid-cols-[1fr_12rem_10rem]">
            <Input
              label="Search evidence"
              type="search"
              placeholder="Title or text"
              value={search}
              onChange={(event) => {
                setSearch(event.target.value)
                setOffset(0)
              }}
            />
            <div className="space-y-1.5">
              <label htmlFor="type-filter" className="block text-sm font-medium text-fg">
                Type
              </label>
              <select
                id="type-filter"
                value={type}
                onChange={(event) => {
                  setType(event.target.value as '' | EvidenceType)
                  setOffset(0)
                }}
                className="w-full rounded-lg border border-line bg-ink-900 px-3 py-2 text-sm text-fg focus:outline-2 focus:outline-cyan-accent"
              >
                <option value="">All types</option>
                {(Object.keys(EVIDENCE_TYPE_LABELS) as EvidenceType[]).map((key) => (
                  <option key={key} value={key}>
                    {EVIDENCE_TYPE_LABELS[key]}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1.5">
              <label htmlFor="evidence-status-filter" className="block text-sm font-medium text-fg">
                Status
              </label>
              <select
                id="evidence-status-filter"
                value={status}
                onChange={(event) => {
                  setStatus(event.target.value as '' | EvidenceStatus)
                  setOffset(0)
                }}
                className="w-full rounded-lg border border-line bg-ink-900 px-3 py-2 text-sm text-fg focus:outline-2 focus:outline-cyan-accent"
              >
                <option value="">All</option>
                <option value="queued">Queued</option>
                <option value="processing">Processing</option>
                <option value="processed">Processed</option>
                <option value="failed">Failed</option>
              </select>
            </div>
          </div>

          {evidenceQuery.isError && !evidenceQuery.data ? (
            <Card role="alert" className="flex items-center justify-between gap-4">
              <p className="text-sm text-bad">
                {errorMessage(evidenceQuery.error, 'Could not load evidence.')}
              </p>
              <Button variant="secondary" onClick={() => void evidenceQuery.refetch()}>
                Try again
              </Button>
            </Card>
          ) : (
            <>
              <DataTable
                caption="Evidence"
                columns={columns}
                rows={evidenceQuery.data?.items ?? []}
                rowKey={(row) => row.id}
                loading={evidenceQuery.isPending}
                emptyTitle={filtering ? 'No matching evidence' : 'No evidence yet'}
                emptyDescription={
                  filtering
                    ? 'Try a different search or filter.'
                    : canAdd
                      ? 'Use "Add evidence" to add the first item.'
                      : 'Evidence added to this case will appear here.'
                }
              />

              {total > 0 && (
                <div className="flex items-center justify-between text-sm text-fg-muted">
                  <p>
                    Showing {from}–{to} of {total}
                  </p>
                  <div className="flex gap-2">
                    <Button
                      variant="secondary"
                      disabled={offset === 0}
                      onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                      aria-label="Previous page"
                    >
                      <ChevronLeft className="h-4 w-4" aria-hidden="true" />
                    </Button>
                    <Button
                      variant="secondary"
                      disabled={offset + PAGE_SIZE >= total}
                      onClick={() => setOffset(offset + PAGE_SIZE)}
                      aria-label="Next page"
                    >
                      <ChevronRight className="h-4 w-4" aria-hidden="true" />
                    </Button>
                  </div>
                </div>
              )}
            </>
          )}

          <AddEvidenceDialog caseId={caseId} open={addOpen} onClose={() => setAddOpen(false)} />
        </>
      )}
    </div>
  )
}