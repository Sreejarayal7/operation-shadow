import { useState } from 'react'
import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'
import { ChevronLeft, ChevronRight, ShieldCheck } from 'lucide-react'
import Button from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import DataTable from '../../components/ui/DataTable'
import type { Column } from '../../components/ui/DataTable'
import Input from '../../components/ui/Input'
import { errorMessage } from '../../lib/api'
import { fetchAuditEvents, verifyAuditChain } from '../../lib/audit'
import type { AuditEvent } from '../../lib/audit'
import { formatDateTime } from '../../lib/format'
import { useDebouncedValue } from '../../lib/useDebouncedValue'

const PAGE_SIZE = 20

function detailText(detail: Record<string, unknown>): string {
  const entries = Object.entries(detail)
  if (entries.length === 0) return 'No extra details'
  return entries.map(([key, value]) => `${key}: ${String(value)}`).join(', ')
}

const columns: Column<AuditEvent>[] = [
  { header: 'Time', render: (row) => formatDateTime(row.created_at) },
  {
    header: 'Action',
    render: (row) => <span className="font-mono text-xs">{row.action}</span>,
  },
  {
    header: 'By',
    render: (row) =>
      row.actor_email ? (
        <div>
          <p className="text-fg">{row.actor_name}</p>
          <p className="text-xs text-fg-muted">{row.actor_email}</p>
        </div>
      ) : (
        <span className="italic text-fg-muted">No signed-in user</span>
      ),
  },
  {
    header: 'Target',
    render: (row) => (row.target_type ? row.target_type : '-'),
  },
  {
    header: 'Details',
    render: (row) => <span className="text-xs text-fg-muted">{detailText(row.detail)}</span>,
  },
]

export default function AuditPage() {
  const [search, setSearch] = useState('')
  const [offset, setOffset] = useState(0)
  const debouncedSearch = useDebouncedValue(search.trim(), 300)

  const query = useQuery({
    queryKey: ['audit-events', { action: debouncedSearch, offset }],
    queryFn: () =>
      fetchAuditEvents({
        action: debouncedSearch || undefined,
        limit: PAGE_SIZE,
        offset,
      }),
    placeholderData: keepPreviousData,
  })

  const verify = useMutation({ mutationFn: verifyAuditChain })

  const total = query.data?.total ?? 0
  const from = total === 0 ? 0 : offset + 1
  const to = Math.min(offset + PAGE_SIZE, total)
  const filtering = debouncedSearch !== ''

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Audit Log</h1>
          <p className="mt-1 text-sm text-fg-muted">
            You see your own actions and the activity in cases you own. Events are linked in a hash
            chain, so tampering can be detected.
          </p>
        </div>
        <Button variant="secondary" loading={verify.isPending} onClick={() => verify.mutate()}>
          <ShieldCheck className="h-4 w-4" aria-hidden="true" />
          Verify chain
        </Button>
      </div>

      {verify.isSuccess && (
        <Card role="status">
          {verify.data.intact ? (
            <p className="text-sm text-ok">
              The audit chain is intact. {verify.data.events_checked} events were checked across
              the whole system.
            </p>
          ) : (
            <p className="text-sm text-bad">
              The audit chain is broken: at least one event has been changed. Contact an
              administrator.
            </p>
          )}
        </Card>
      )}
      {verify.isError && (
        <Card role="alert">
          <p className="text-sm text-bad">
            {errorMessage(verify.error, 'Could not verify the audit chain.')}
          </p>
        </Card>
      )}

      <div className="max-w-sm">
        <Input
          label="Filter by action"
          type="search"
          placeholder="For example: case, auth, candidate"
          value={search}
          onChange={(event) => {
            setSearch(event.target.value)
            setOffset(0)
          }}
        />
      </div>

      {query.isError && !query.data ? (
        <Card role="alert" className="flex items-center justify-between gap-4">
          <p className="text-sm text-bad">
            {errorMessage(query.error, 'Could not load the audit log.')}
          </p>
          <Button variant="secondary" onClick={() => void query.refetch()}>
            Try again
          </Button>
        </Card>
      ) : (
        <>
          <DataTable
            caption="Audit events"
            columns={columns}
            rows={query.data?.items ?? []}
            rowKey={(row) => String(row.id)}
            loading={query.isPending}
            emptyTitle={filtering ? 'No matching events' : 'No events yet'}
            emptyDescription={
              filtering ? 'Try a different action prefix.' : 'Your activity will appear here.'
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
    </div>
  )
}