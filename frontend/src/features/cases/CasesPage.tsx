import { useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { ChevronLeft, ChevronRight, Plus } from 'lucide-react'
import Button from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import DataTable from '../../components/ui/DataTable'
import type { Column } from '../../components/ui/DataTable'
import Input from '../../components/ui/Input'
import { errorMessage } from '../../lib/api'
import { fetchCases } from '../../lib/cases'
import type { CaseItem, CaseStatus } from '../../lib/cases'
import { useDebouncedValue } from '../../lib/useDebouncedValue'
import { useAuth } from '../auth/AuthContext'
import CreateCaseDialog from './CreateCaseDialog'

const PAGE_SIZE = 10

export function StatusBadge({ status }: { status: CaseStatus }) {
  const style = status === 'active' ? 'bg-ok/15 text-ok' : 'bg-ink-700 text-fg-muted'
  return (
    <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium capitalize ${style}`}>
      {status}
    </span>
  )
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })
}

const columns: Column<CaseItem>[] = [
  {
    header: 'Case',
    render: (row) => (
      <div>
        <Link
          to={`/cases/${row.id}`}
          className="font-medium text-fg hover:text-cyan-accent hover:underline"
        >
          {row.title}
        </Link>
        <p className="font-mono text-xs text-fg-muted">{row.case_code}</p>
      </div>
    ),
  },
  { header: 'Status', render: (row) => <StatusBadge status={row.status} /> },
  { header: 'My role', render: (row) => <span className="capitalize">{row.my_role}</span> },
  { header: 'Last updated', render: (row) => formatDate(row.updated_at) },
]

export default function CasesPage() {
  const { user } = useAuth()
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState<'' | CaseStatus>('')
  const [offset, setOffset] = useState(0)
  const [createOpen, setCreateOpen] = useState(false)

  const debouncedSearch = useDebouncedValue(search.trim(), 300)

  const query = useQuery({
    queryKey: ['cases', { q: debouncedSearch, status, offset }],
    queryFn: () =>
      fetchCases({
        q: debouncedSearch,
        status: status || undefined,
        limit: PAGE_SIZE,
        offset,
      }),
    placeholderData: keepPreviousData, // keep showing the old rows while new ones load
  })

  const total = query.data?.total ?? 0
  const from = total === 0 ? 0 : offset + 1
  const to = Math.min(offset + PAGE_SIZE, total)
  const filtering = debouncedSearch !== '' || status !== ''

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Cases</h1>
          <p className="mt-1 text-sm text-fg-muted">Cases you have access to.</p>
        </div>
        {user?.role !== 'viewer' && (
          <Button onClick={() => setCreateOpen(true)}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            New case
          </Button>
        )}
      </div>

      <div className="grid gap-4 sm:grid-cols-[1fr_12rem]">
        <Input
          label="Search cases"
          type="search"
          placeholder="Title, code or description"
          value={search}
          onChange={(event) => {
            setSearch(event.target.value)
            setOffset(0)
          }}
        />
        <div className="space-y-1.5">
          <label htmlFor="status-filter" className="block text-sm font-medium text-fg">
            Status
          </label>
          <select
            id="status-filter"
            value={status}
            onChange={(event) => {
              setStatus(event.target.value as '' | CaseStatus)
              setOffset(0)
            }}
            className="w-full rounded-lg border border-line bg-ink-900 px-3 py-2 text-sm text-fg focus:outline-2 focus:outline-cyan-accent"
          >
            <option value="">All</option>
            <option value="active">Active</option>
            <option value="archived">Archived</option>
          </select>
        </div>
      </div>

      {query.isError && !query.data ? (
        <Card role="alert" className="flex items-center justify-between gap-4">
          <p className="text-sm text-bad">{errorMessage(query.error, 'Could not load cases.')}</p>
          <Button variant="secondary" onClick={() => void query.refetch()}>
            Try again
          </Button>
        </Card>
      ) : (
        <>
          <DataTable
            caption="Cases"
            columns={columns}
            rows={query.data?.items ?? []}
            rowKey={(row) => row.id}
            loading={query.isPending}
            emptyTitle={filtering ? 'No matching cases' : 'No cases yet'}
            emptyDescription={
              filtering
                ? 'Try a different search or status filter.'
                : 'Create your first case to get started.'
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

      <CreateCaseDialog open={createOpen} onClose={() => setCreateOpen(false)} />
    </div>
  )
}