import { useMemo, useState } from 'react'
import axios from 'axios'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ArrowLeft, ChevronLeft, ChevronRight, Clock, FolderX, TriangleAlert, X } from 'lucide-react'
import Button from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { EmptyState, Skeleton } from '../../components/ui/Feedback'
import Input from '../../components/ui/Input'
import { errorMessage } from '../../lib/api'
import { fetchCase } from '../../lib/cases'
import { ENTITY_TYPE_LABELS, EVIDENCE_TYPE_LABELS } from '../../lib/evidence'
import type { EvidenceType, TimeCertainty } from '../../lib/evidence'
import { fetchEntity } from '../../lib/graph'
import { fetchTimeline } from '../../lib/timeline'
import type { TimelineItem } from '../../lib/timeline'
import { useDebouncedValue } from '../../lib/useDebouncedValue'
import { StatusBadge } from '../cases/CasesPage'
import { EventTime, EvidenceStatusBadge, EvidenceTypeLabel } from '../evidence/EvidenceBadges'
import { NODE_COLORS } from '../graph/graphStyle'
import EntityPicker from './EntityPicker'

const PAGE_SIZE = 25
const FIELD_CLASS =
  'w-full rounded-lg border border-line bg-ink-900 px-3 py-2 text-sm text-fg focus:outline-2 focus:outline-cyan-accent'

interface DayGroup {
  label: string
  undated: boolean
  items: TimelineItem[]
}

function dayLabel(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    weekday: 'long',
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  })
}

function groupByDay(items: TimelineItem[]): DayGroup[] {
  const groups: DayGroup[] = []
  for (const item of items) {
    const undated = item.event_time === null
    const label = undated ? 'No time recorded' : dayLabel(item.event_time as string)
    const last = groups[groups.length - 1]
    if (last && last.label === label) {
      last.items.push(item)
    } else {
      groups.push({ label, undated, items: [item] })
    }
  }
  return groups
}

function Dot({ certainty }: { certainty: TimeCertainty }) {
  const style =
    certainty === 'exact'
      ? 'border-cyan-accent bg-cyan-accent'
      : certainty === 'approximate'
        ? 'border-cyan-accent bg-ink-900'
        : 'border-dashed border-fg-muted bg-ink-900'
  return (
    <span
      aria-hidden="true"
      className={`absolute -left-[31px] top-4 h-3.5 w-3.5 rounded-full border-2 ${style}`}
    />
  )
}

interface TimelineCardProps {
  caseId: string
  item: TimelineItem
  onPickEntity: (entityId: string) => void
}

function TimelineCard({ caseId, item, onPickEntity }: TimelineCardProps) {
  return (
    <li className="relative">
      <Dot certainty={item.time_certainty} />
      <Card className="space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <Link
              to={`/cases/${caseId}/evidence/${item.id}`}
              className="break-words text-base font-semibold hover:text-cyan-accent hover:underline"
            >
              {item.title}
            </Link>
            <p className="mt-1 text-xs text-fg-muted">
              <EvidenceTypeLabel type={item.evidence_type} />
              {item.location_text && <> · {item.location_text}</>}
              {item.source === 'upload' && <> · uploaded file</>}
            </p>
          </div>
          <EvidenceStatusBadge status={item.status} />
        </div>

        <p className="text-sm text-fg">
          <EventTime time={item.event_time} certainty={item.time_certainty} />
        </p>
        {item.time_warning && (
          <p role="alert" className="flex items-center gap-2 text-xs text-warn">
            <TriangleAlert className="h-4 w-4" aria-hidden="true" />
            {item.time_warning} Check the date.
          </p>
        )}

        {item.entities.length > 0 && (
          <ul className="flex flex-wrap gap-2" aria-label="Records found in this evidence">
            {item.entities.map((entity) => (
              <li key={entity.id}>
                <button
                  type="button"
                  onClick={() => onPickEntity(entity.id)}
                  title={`Show only evidence mentioning this ${ENTITY_TYPE_LABELS[entity.entity_type].toLowerCase()}`}
                  className="flex items-center gap-2 rounded-full border border-line bg-ink-900 px-3 py-1 text-xs hover:bg-ink-700"
                >
                  <span
                    aria-hidden="true"
                    className="inline-block h-2.5 w-2.5 rounded-full"
                    style={{ backgroundColor: NODE_COLORS[entity.entity_type] }}
                  />
                  <span className="break-all">{entity.label}</span>
                </button>
              </li>
            ))}
            {item.entities_truncated && (
              <li className="self-center text-xs text-fg-muted">
                and more ({item.mention_count} mentions in total)
              </li>
            )}
          </ul>
        )}
        {item.entities.length === 0 && item.status === 'processed' && (
          <p className="text-xs text-fg-muted">No records were found in this evidence.</p>
        )}
      </Card>
    </li>
  )
}

export default function TimelinePage() {
  const { caseId = '' } = useParams()
  const [searchParams, setSearchParams] = useSearchParams()
  const entityId = searchParams.get('entity')

  const [search, setSearch] = useState('')
  const [type, setType] = useState<'' | EvidenceType>('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [order, setOrder] = useState<'asc' | 'desc'>('asc')
  const [includeUndated, setIncludeUndated] = useState(true)
  const [includeGroup, setIncludeGroup] = useState(false)
  const [offset, setOffset] = useState(0)

  const debouncedSearch = useDebouncedValue(search.trim(), 300)
  const rangeInvalid = dateFrom !== '' && dateTo !== '' && dateFrom > dateTo
  const hasDateRange = dateFrom !== '' || dateTo !== ''

  const caseQuery = useQuery({
    queryKey: ['case', caseId],
    queryFn: () => fetchCase(caseId),
    enabled: caseId !== '',
  })

  const entityQuery = useQuery({
    queryKey: ['entity', caseId, entityId],
    queryFn: () => fetchEntity(caseId, entityId as string),
    enabled: caseId !== '' && entityId !== null && caseQuery.isSuccess,
  })

  const timelineQuery = useQuery({
    queryKey: [
      'timeline',
      caseId,
      { q: debouncedSearch, type, dateFrom, dateTo, order, includeUndated, entityId, includeGroup, offset },
    ],
    queryFn: () =>
      fetchTimeline(caseId, {
        q: debouncedSearch,
        types: type || undefined,
        entity_id: entityId ?? undefined,
        include_confirmed_group: includeGroup,
        // Local start and end of the chosen days.
        date_from: dateFrom ? new Date(`${dateFrom}T00:00:00`).toISOString() : undefined,
        date_to: dateTo ? new Date(`${dateTo}T23:59:59.999`).toISOString() : undefined,
        include_undated: includeUndated,
        order,
        limit: PAGE_SIZE,
        offset,
      }),
    enabled: caseId !== '' && caseQuery.isSuccess && !rangeInvalid,
    placeholderData: keepPreviousData,
    staleTime: 0,
    // Keep checking while any item is waiting to be processed.
    refetchInterval: (query) =>
      query.state.data?.items.some((item) => item.status === 'queued' || item.status === 'processing')
        ? 3000
        : false,
  })

  const data = timelineQuery.data
  const groups = useMemo(() => groupByDay(data?.items ?? []), [data])

  function pickEntity(id: string) {
    setSearchParams({ entity: id }, { replace: true })
    setOffset(0)
  }

  function clearEntity() {
    setSearchParams({}, { replace: true })
    setIncludeGroup(false)
    setOffset(0)
  }

  const notFound =
    axios.isAxiosError(caseQuery.error) &&
    (caseQuery.error.response?.status === 404 || caseQuery.error.response?.status === 422)
  const item = caseQuery.data
  const total = data?.total ?? 0
  const from = total === 0 ? 0 : offset + 1
  const to = Math.min(offset + PAGE_SIZE, total)
  const filtering = debouncedSearch !== '' || type !== '' || hasDateRange || entityId !== null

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
          <Skeleton className="h-64 w-full" />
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
          <div>
            <div className="flex flex-wrap items-center gap-3">
              <h1 className="text-2xl font-semibold">Timeline</h1>
              <StatusBadge status={item.status} />
            </div>
            <p className="mt-1 text-sm text-fg-muted">
              {item.title} · <span className="font-mono">{item.case_code}</span>
            </p>
          </div>

          <p role="note" className="rounded-lg bg-ink-900 p-3 text-sm text-fg-muted">
            Evidence is placed by the time given for it. A filled dot is an exact time, a ring
            marked &ldquo;~ approx.&rdquo; is approximate, and a dashed ring means no time was
            recorded. Items with no time are never guessed. They are listed last.
          </p>

          <Card className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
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
                <label htmlFor="timeline-type" className="block text-sm font-medium text-fg">
                  Type
                </label>
                <select
                  id="timeline-type"
                  value={type}
                  onChange={(event) => {
                    setType(event.target.value as '' | EvidenceType)
                    setOffset(0)
                  }}
                  className={FIELD_CLASS}
                >
                  <option value="">All types</option>
                  {(Object.keys(EVIDENCE_TYPE_LABELS) as EvidenceType[]).map((key) => (
                    <option key={key} value={key}>
                      {EVIDENCE_TYPE_LABELS[key]}
                    </option>
                  ))}
                </select>
              </div>
              <Input
                label="From date"
                type="date"
                value={dateFrom}
                onChange={(event) => {
                  setDateFrom(event.target.value)
                  setOffset(0)
                }}
              />
              <Input
                label="To date"
                type="date"
                value={dateTo}
                onChange={(event) => {
                  setDateTo(event.target.value)
                  setOffset(0)
                }}
                error={rangeInvalid ? 'The end date is before the start date.' : undefined}
              />
            </div>

            <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
              <div className="flex items-center gap-2 text-sm">
                <label htmlFor="timeline-order">Order</label>
                <select
                  id="timeline-order"
                  value={order}
                  onChange={(event) => {
                    setOrder(event.target.value as 'asc' | 'desc')
                    setOffset(0)
                  }}
                  className="rounded-lg border border-line bg-ink-900 px-3 py-2 text-sm text-fg focus:outline-2 focus:outline-cyan-accent"
                >
                  <option value="asc">Oldest first</option>
                  <option value="desc">Newest first</option>
                </select>
              </div>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={includeUndated && !hasDateRange}
                  disabled={hasDateRange}
                  onChange={(event) => {
                    setIncludeUndated(event.target.checked)
                    setOffset(0)
                  }}
                />
                Include items with no time
              </label>
              {hasDateRange && (
                <span className="text-xs text-fg-muted">
                  A date range leaves out items with no time, because they cannot be placed in it.
                </span>
              )}
              {(search || type || hasDateRange || entityId) && (
                <Button
                  variant="ghost"
                  onClick={() => {
                    setSearch('')
                    setType('')
                    setDateFrom('')
                    setDateTo('')
                    setIncludeUndated(true)
                    clearEntity()
                  }}
                >
                  Clear filters
                </Button>
              )}
            </div>

            {entityId ? (
              <div className="space-y-2 rounded-xl border border-line p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-sm">
                    Only evidence mentioning{' '}
                    {entityQuery.data ? (
                      <span className="inline-flex items-center gap-2 font-medium">
                        <span
                          aria-hidden="true"
                          className="inline-block h-3 w-3 rounded-full"
                          style={{ backgroundColor: NODE_COLORS[entityQuery.data.entity_type] }}
                        />
                        {entityQuery.data.canonical_value}
                      </span>
                    ) : entityQuery.isError ? (
                      <span className="text-bad">a record that could not be loaded</span>
                    ) : (
                      '…'
                    )}
                  </p>
                  <Button variant="ghost" onClick={clearEntity} aria-label="Remove the record filter">
                    <X className="h-4 w-4" aria-hidden="true" />
                    Remove
                  </Button>
                </div>
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={includeGroup}
                    onChange={(event) => {
                      setIncludeGroup(event.target.checked)
                      setOffset(0)
                    }}
                  />
                  Also include records an analyst joined to it with confirmed links
                </label>
                {includeGroup && data && (
                  <p className="text-xs text-fg-muted">
                    Using {data.filter_entity_ids.length} record
                    {data.filter_entity_ids.length === 1 ? '' : 's'}.
                  </p>
                )}
              </div>
            ) : (
              <EntityPicker caseId={caseId} onPick={pickEntity} />
            )}
          </Card>

          {timelineQuery.isPending && !rangeInvalid && (
            <div className="space-y-3" aria-busy="true">
              <Skeleton className="h-28 w-full" />
              <Skeleton className="h-28 w-full" />
            </div>
          )}

          {timelineQuery.isError && !data && (
            <Card role="alert" className="flex items-center justify-between gap-4">
              <p className="text-sm text-bad">{errorMessage(timelineQuery.error, 'Could not load the timeline.')}</p>
              <Button variant="secondary" onClick={() => void timelineQuery.refetch()}>
                Try again
              </Button>
            </Card>
          )}

          {data && data.items.length === 0 && (
            <EmptyState
              icon={Clock}
              title={filtering ? 'No matching evidence' : 'No evidence yet'}
              description={
                filtering
                  ? 'Try different filters.'
                  : 'Evidence you add to this case will appear here.'
              }
            />
          )}

          {data && data.items.length > 0 && (
            <>
              {data.undated_total > 0 && (
                <p role="status" className="text-sm text-fg-muted">
                  {data.undated_total} item{data.undated_total === 1 ? ' has' : 's have'} no time
                  recorded and {data.undated_total === 1 ? 'is' : 'are'} listed last.
                </p>
              )}
              <div className="space-y-8">
                {groups.map((group) => (
                  <section key={group.label} aria-label={group.label}>
                    <h2
                      className={`mb-3 text-sm font-semibold ${group.undated ? 'italic text-fg-muted' : 'text-fg'}`}
                    >
                      {group.label}
                    </h2>
                    <ol className="ml-2 space-y-4 border-l border-line pl-6">
                      {group.items.map((entry) => (
                        <TimelineCard key={entry.id} caseId={caseId} item={entry} onPickEntity={pickEntity} />
                      ))}
                    </ol>
                  </section>
                ))}
              </div>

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
            </>
          )}
        </>
      )}
    </div>
  )
}