import { useState } from 'react'
import axios from 'axios'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, ChevronLeft, ChevronRight, FolderX } from 'lucide-react'
import Button from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import DataTable from '../../components/ui/DataTable'
import type { Column } from '../../components/ui/DataTable'
import { EmptyState, Skeleton } from '../../components/ui/Feedback'
import Input from '../../components/ui/Input'
import { errorMessage } from '../../lib/api'
import { fetchCase } from '../../lib/cases'
import { fetchEntityList } from '../../lib/entities'
import type { EntityListItem } from '../../lib/entities'
import { ENTITY_TYPE_LABELS } from '../../lib/evidence'
import type { EntityType } from '../../lib/evidence'
import { useDebouncedValue } from '../../lib/useDebouncedValue'
import { StatusBadge } from '../cases/CasesPage'

const PAGE_SIZE = 15

export default function EntitiesPage() {
  const { caseId = '' } = useParams()
  const [search, setSearch] = useState('')
  const [type, setType] = useState<'' | EntityType>('')
  const [offset, setOffset] = useState(0)

  const debouncedSearch = useDebouncedValue(search.trim(), 300)

  const caseQuery = useQuery({
    queryKey: ['case', caseId],
    queryFn: () => fetchCase(caseId),
    enabled: caseId !== '',
  })

  const entityQuery = useQuery({
    queryKey: ['entities', caseId, { q: debouncedSearch, type, offset }],
    queryFn: () =>
      fetchEntityList(caseId, {
        q: debouncedSearch || undefined,
        entity_type: type || undefined,
        limit: PAGE_SIZE,
        offset,
      }),
    enabled: caseId !== '' && caseQuery.isSuccess,
    placeholderData: keepPreviousData,
  })

  const notFound =
    axios.isAxiosError(caseQuery.error) &&
    (caseQuery.error.response?.status === 404 || caseQuery.error.response?.status === 422)

  const item = caseQuery.data
  const total = entityQuery.data?.total ?? 0
  const from = total === 0 ? 0 : offset + 1
  const to = Math.min(offset + PAGE_SIZE, total)
  const filtering = debouncedSearch !== '' || type !== ''

  const columns: Column<EntityListItem>[] = [
    {
      header: 'Entity',
      render: (row) => (
        <div>
          <Link
            to={`/cases/${caseId}/entities/${row.id}`}
            className="font-medium text-fg hover:text-cyan-accent hover:underline"
          >
            {row.canonical_value}
          </Link>
          <p className="text-xs text-fg-muted">Normalized: {row.normalized_value}</p>
        </div>
      ),
    },
    { header: 'Type', render: (row) => ENTITY_TYPE_LABELS[row.entity_type] },
    { header: 'Mentions', render: (row) => row.mention_count },
    { header: 'Evidence items', render: (row) => row.evidence_count },
  ]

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
          <div>
            <div className="flex flex-wrap items-center gap-3">
              <h1 className="text-2xl font-semibold">Entities</h1>
              <StatusBadge status={item.status} />
            </div>
            <p className="mt-1 text-sm text-fg-muted">
              {item.title} - <span className="font-mono">{item.case_code}</span>
            </p>
            <p className="mt-1 text-xs text-fg-muted">
              Entities are extracted automatically. Two similar entities are only merged if a
              reviewer accepts a suggested link.
            </p>
          </div>

          <div className="grid gap-4 sm:grid-cols-[1fr_12rem]">
            <Input
              label="Search entities"
              type="search"
              placeholder="Name, plate, phone..."
              value={search}
              onChange={(event) => {
                setSearch(event.target.value)
                setOffset(0)
              }}
            />
            <div className="space-y-1.5">
              <label htmlFor="entity-type-filter" className="block text-sm font-medium text-fg">
                Type
              </label>
              <select
                id="entity-type-filter"
                value={type}
                onChange={(event) => {
                  setType(event.target.value as '' | EntityType)
                  setOffset(0)
                }}
                className="w-full rounded-lg border border-line bg-ink-900 px-3 py-2 text-sm text-fg focus:outline-2 focus:outline-cyan-accent"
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

          {entityQuery.isError && !entityQuery.data ? (
            <Card role="alert" className="flex items-center justify-between gap-4">
              <p className="text-sm text-bad">
                {errorMessage(entityQuery.error, 'Could not load entities.')}
              </p>
              <Button variant="secondary" onClick={() => void entityQuery.refetch()}>
                Try again
              </Button>
            </Card>
          ) : (
            <>
              <DataTable
                caption="Entities"
                columns={columns}
                rows={entityQuery.data?.items ?? []}
                rowKey={(row) => row.id}
                loading={entityQuery.isPending}
                emptyTitle={filtering ? 'No matching entities' : 'No entities yet'}
                emptyDescription={
                  filtering
                    ? 'Try a different search or filter.'
                    : 'Entities appear after evidence has been processed.'
                }
              />

              {total > 0 && (
                <div className="flex items-center justify-between text-sm text-fg-muted">
                  <p>
                    Showing {from} to {to} of {total}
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
        </>
      )}
    </div>
  )
}