import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, FolderX } from 'lucide-react'
import Button from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import DataTable from '../../components/ui/DataTable'
import type { Column } from '../../components/ui/DataTable'
import { EmptyState, Skeleton } from '../../components/ui/Feedback'
import { errorMessage } from '../../lib/api'
import type { Candidate, SourceMention } from '../../lib/candidates'
import { fetchEntity } from '../../lib/entities'
import { ENTITY_TYPE_LABELS } from '../../lib/evidence'

const STATUS_STYLES: Record<string, string> = {
  pending: 'bg-warn/15 text-warn',
  accepted: 'bg-ok/15 text-ok',
  rejected: 'bg-bad/15 text-bad',
}

export default function EntityDetailPage() {
  const { caseId = '', entityId = '' } = useParams()

  const query = useQuery({
    queryKey: ['entity', caseId, entityId],
    queryFn: () => fetchEntity(caseId, entityId),
    enabled: caseId !== '' && entityId !== '',
  })

  const notFound =
    axios.isAxiosError(query.error) &&
    (query.error.response?.status === 404 || query.error.response?.status === 422)

  const entity = query.data

  const sourceColumns: Column<SourceMention>[] = [
    {
      header: 'Evidence',
      render: (row) => (
        <Link
          to={`/cases/${caseId}/evidence/${row.evidence_id}`}
          className="font-medium text-fg hover:text-cyan-accent hover:underline"
        >
          {row.evidence_title}
        </Link>
      ),
    },
    {
      header: 'Written as',
      render: (row) => <span className="font-mono text-xs">{row.surface_text}</span>,
    },
    {
      header: 'Position',
      render: (row) =>
        row.start_char === null || row.end_char === null
          ? 'Form field'
          : `${row.start_char} to ${row.end_char}`,
    },
    { header: 'Extracted by', render: (row) => row.extractor },
  ]

  const linkColumns: Column<Candidate>[] = [
    {
      header: 'Other entity',
      render: (row) => {
        const other = row.entity_a.id === entityId ? row.entity_b : row.entity_a
        return (
          <Link
            to={`/cases/${caseId}/entities/${other.id}`}
            className="font-medium text-fg hover:text-cyan-accent hover:underline"
          >
            {other.canonical_value}
          </Link>
        )
      },
    },
    {
      header: 'String similarity',
      render: (row) => row.similarity_score.toFixed(2),
    },
    {
      header: 'Review status',
      render: (row) => (
        <span
          className={`rounded-full px-2.5 py-0.5 text-xs font-medium capitalize ${STATUS_STYLES[row.status] ?? ''}`}
        >
          {row.status}
        </span>
      ),
    },
    { header: 'Config', render: (row) => row.config_version },
  ]

  return (
    <div className="space-y-6">
      <Link
        to={`/cases/${caseId}/entities`}
        className="inline-flex items-center gap-2 text-sm text-fg-muted hover:text-fg"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        All entities
      </Link>

      {query.isPending && (
        <div className="space-y-4" aria-busy="true">
          <Skeleton className="h-8 w-1/2" />
          <Skeleton className="h-40 w-full" />
        </div>
      )}

      {notFound && (
        <EmptyState
          icon={FolderX}
          title="Entity not found"
          description="It may not exist in this case, or you may not have access to it."
          action={
            <Link
              to={`/cases/${caseId}/entities`}
              className="text-sm font-medium text-cyan-accent hover:underline"
            >
              Back to entities
            </Link>
          }
        />
      )}

      {query.isError && !notFound && (
        <Card role="alert" className="flex items-center justify-between gap-4">
          <p className="text-sm text-bad">
            {errorMessage(query.error, 'Could not load this entity.')}
          </p>
          <Button variant="secondary" onClick={() => void query.refetch()}>
            Try again
          </Button>
        </Card>
      )}

      {entity && (
        <>
          <div>
            <h1 className="text-2xl font-semibold">{entity.canonical_value}</h1>
            <p className="mt-1 text-sm text-fg-muted">
              {ENTITY_TYPE_LABELS[entity.entity_type]} - normalized as{' '}
              <span className="font-mono">{entity.normalized_value}</span>
            </p>
            <p className="mt-1 text-sm text-fg-muted">
              {entity.mention_count} mentions in {entity.evidence_count} evidence items
            </p>
          </div>

          <Card>
            <h2 className="text-base font-semibold">Where it was found</h2>
            <p className="mt-1 text-sm text-fg-muted">
              The text exactly as written in each evidence item.
            </p>
            <div className="mt-4">
              <DataTable
                caption="Sources of this entity"
                columns={sourceColumns}
                rows={entity.sources}
                rowKey={(row) => `${row.evidence_id}-${row.start_char}-${row.surface_text}`}
                emptyTitle="No sources"
                emptyDescription="This entity has no recorded mentions."
              />
              {entity.sources_truncated && (
                <p className="mt-2 text-xs text-fg-muted">
                  Showing the first {entity.sources.length} mentions only.
                </p>
              )}
            </div>
          </Card>

          <Card>
            <h2 className="text-base font-semibold">Suggested links</h2>
            <p className="mt-1 text-sm text-fg-muted">
              These are suggestions for human review. Similarity is string similarity, not a
              probability that two records are the same.
            </p>
            <div className="mt-4">
              <DataTable
                caption="Suggested links for this entity"
                columns={linkColumns}
                rows={entity.candidates}
                rowKey={(row) => row.id}
                emptyTitle="No suggested links"
                emptyDescription="No similar entities were found for this one."
              />
              {entity.candidates.length > 0 && (
                <Link
                  to={`/cases/${caseId}/review`}
                  className="mt-3 inline-block text-sm font-medium text-cyan-accent hover:underline"
                >
                  Open the Review Center
                </Link>
              )}
            </div>
          </Card>
        </>
      )}
    </div>
  )
}