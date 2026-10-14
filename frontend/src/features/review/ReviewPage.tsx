import { useState } from 'react'
import axios from 'axios'
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ArrowLeft, ChevronLeft, ChevronRight, ClipboardCheck, FolderX, Search } from 'lucide-react'
import Button from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { EmptyState, Skeleton } from '../../components/ui/Feedback'
import { useToast } from '../../components/ui/Toast'
import { errorMessage } from '../../lib/api'
import { fetchCandidates, generateCandidates } from '../../lib/candidates'
import type { CandidateStatus } from '../../lib/candidates'
import { fetchCase } from '../../lib/cases'
import { ENTITY_TYPE_LABELS } from '../../lib/evidence'
import type { EntityType } from '../../lib/evidence'
import { StatusBadge } from '../cases/CasesPage'
import CandidateDetailPanel, { CandidateStatusBadge } from './CandidateDetailPanel'
import DecisionPanel from './DecisionPanel'

const PAGE_SIZE = 15
const FIELD_CLASS =
  'w-full rounded-lg border border-line bg-ink-900 px-3 py-2 text-sm text-fg focus:outline-2 focus:outline-cyan-accent'

const percent = (value: number) => `${Math.round(value * 100)}%`

export default function ReviewPage() {
  const { caseId = '' } = useParams()
  const [searchParams, setSearchParams] = useSearchParams()
  const selectedId = searchParams.get('candidate')
  const queryClient = useQueryClient()
  const { notify } = useToast()

  const [status, setStatus] = useState<'' | CandidateStatus>('pending')
  const [type, setType] = useState<'' | EntityType>('')
  const [offset, setOffset] = useState(0)

  const caseQuery = useQuery({
    queryKey: ['case', caseId],
    queryFn: () => fetchCase(caseId),
    enabled: caseId !== '',
  })

  const listQuery = useQuery({
    queryKey: ['candidates', caseId, { status, type, offset }],
    queryFn: () =>
      fetchCandidates(caseId, {
        status: status || undefined,
        entity_type: type || undefined,
        limit: PAGE_SIZE,
        offset,
      }),
    enabled: caseId !== '' && caseQuery.isSuccess,
    placeholderData: keepPreviousData,
  })

  const generate = useMutation({
    mutationFn: () => generateCandidates(caseId),
    onSuccess: (summary) => {
      void queryClient.invalidateQueries({ queryKey: ['candidates', caseId] })
      void queryClient.invalidateQueries({ queryKey: ['candidate', caseId] })
      notify(
        'success',
        `Compared ${summary.compared_pairs} pair(s): ${summary.created} new, ${summary.updated} updated, ` +
          `${summary.removed_stale} removed, ${summary.kept_decided} already decided.`,
      )
      const skipped = Object.entries(summary.skipped_types)
      if (skipped.length > 0) {
        notify(
          'info',
          `Too many entities to compare: ${skipped.map(([name, count]) => `${name} (${count})`).join(', ')}.`,
        )
      }
    },
    onError: (error) => notify('error', errorMessage(error, 'Could not find matches.')),
  })

  const notFound =
    axios.isAxiosError(caseQuery.error) &&
    (caseQuery.error.response?.status === 404 || caseQuery.error.response?.status === 422)

  const item = caseQuery.data
  const canGenerate = item !== undefined && item.my_role !== 'viewer' && item.status === 'active'
  const total = listQuery.data?.total ?? 0
  const from = total === 0 ? 0 : offset + 1
  const to = Math.min(offset + PAGE_SIZE, total)

  function select(id: string) {
    setSearchParams({ candidate: id }, { replace: true })
  }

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
          <p className="text-sm text-bad">{errorMessage(caseQuery.error, 'Could not load this case.')}</p>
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
                <h1 className="text-2xl font-semibold">Review Center</h1>
                <StatusBadge status={item.status} />
              </div>
              <p className="mt-1 text-sm text-fg-muted">
                {item.title} · <span className="font-mono">{item.case_code}</span>
              </p>
            </div>
            {canGenerate && (
              <Button loading={generate.isPending} onClick={() => generate.mutate()}>
                <Search className="h-4 w-4" aria-hidden="true" />
                Find matches
              </Button>
            )}
          </div>

          <p role="note" className="rounded-lg bg-ink-900 p-3 text-sm text-fg-muted">
            These are suggestions for human review. A score shows how similar two pieces of text are.
            It is not the chance that they are the same person or thing, and it is not evidence of
            identity or wrongdoing. Nothing here is merged or confirmed until an analyst decides.
          </p>

          <div className="grid gap-6 lg:grid-cols-[22rem_1fr]">
            <section aria-label="Suggestions" className="space-y-4">
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <label htmlFor="candidate-status" className="block text-sm font-medium text-fg">
                    Status
                  </label>
                  <select
                    id="candidate-status"
                    value={status}
                    onChange={(event) => {
                      setStatus(event.target.value as '' | CandidateStatus)
                      setOffset(0)
                    }}
                    className={FIELD_CLASS}
                  >
                    <option value="pending">Pending</option>
                    <option value="accepted">Accepted</option>
                    <option value="rejected">Rejected</option>
                    <option value="">All</option>
                  </select>
                </div>
                <div className="space-y-1.5">
                  <label htmlFor="candidate-type" className="block text-sm font-medium text-fg">
                    Type
                  </label>
                  <select
                    id="candidate-type"
                    value={type}
                    onChange={(event) => {
                      setType(event.target.value as '' | EntityType)
                      setOffset(0)
                    }}
                    className={FIELD_CLASS}
                  >
                    <option value="">All types</option>
                    {(Object.keys(ENTITY_TYPE_LABELS) as EntityType[]).map((key) => (
                      <option key={key} value={key}>
                        {ENTITY_TYPE_LABELS[key]}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {listQuery.isPending && (
                <div className="space-y-2" aria-busy="true">
                  <Skeleton className="h-24 w-full" />
                  <Skeleton className="h-24 w-full" />
                </div>
              )}

              {listQuery.isError && !listQuery.data && (
                <Card role="alert" className="space-y-3">
                  <p className="text-sm text-bad">
                    {errorMessage(listQuery.error, 'Could not load suggestions.')}
                  </p>
                  <Button variant="secondary" onClick={() => void listQuery.refetch()}>
                    Try again
                  </Button>
                </Card>
              )}

              {listQuery.data && listQuery.data.items.length === 0 && (
                <EmptyState
                  icon={ClipboardCheck}
                  title="No suggestions"
                  description={
                    canGenerate
                      ? 'Add evidence, wait until it is processed, then click "Find matches".'
                      : 'Nothing matches the current filters.'
                  }
                />
              )}

              {listQuery.data && listQuery.data.items.length > 0 && (
                <ul className="space-y-2">
                  {listQuery.data.items.map((candidate) => {
                    const isSelected = candidate.id === selectedId
                    return (
                      <li key={candidate.id}>
                        <button
                          type="button"
                          onClick={() => select(candidate.id)}
                          aria-current={isSelected ? 'true' : undefined}
                          className={`w-full rounded-xl border p-3 text-left transition ${
                            isSelected
                              ? 'border-cyan-accent bg-ink-700'
                              : 'border-line bg-ink-800/70 hover:bg-ink-700/60'
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-xs text-fg-muted">
                              {ENTITY_TYPE_LABELS[candidate.entity_type]}
                            </span>
                            <span className="text-sm font-semibold">
                              {percent(candidate.similarity_score)}
                            </span>
                          </div>
                          <p className="mt-1 break-words text-sm text-fg">
                            {candidate.entity_a.canonical_value}
                          </p>
                          <p className="text-xs text-fg-muted">compared with</p>
                          <p className="break-words text-sm text-fg">
                            {candidate.entity_b.canonical_value}
                          </p>
                          <div className="mt-2">
                            <CandidateStatusBadge status={candidate.status} />
                          </div>
                        </button>
                      </li>
                    )
                  })}
                </ul>
              )}

              {total > 0 && (
                <div className="flex items-center justify-between text-sm text-fg-muted">
                  <p>
                    {from}–{to} of {total}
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
            </section>

            <section aria-label="Suggestion details">
              {selectedId ? (
                <div className="space-y-6">
                  <CandidateDetailPanel key={selectedId} caseId={caseId} candidateId={selectedId} />
                  <DecisionPanel
                    key={`decision-${selectedId}`}
                    caseId={caseId}
                    candidateId={selectedId}
                    canDecide={canGenerate}
                  />
                </div>
              ) : (
                <EmptyState
                  icon={ClipboardCheck}
                  title="Select a suggestion"
                  description="Choose one from the list to see how the two records compare."
                />
              )}
            </section>
          </div>
        </>
      )}
    </div>
  )
}