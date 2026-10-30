import { useState } from 'react'
import type { ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Database, FlaskConical, History, Layers } from 'lucide-react'
import Button from '../../components/ui/Button'
import { Card, StatCard } from '../../components/ui/Card'
import DataTable from '../../components/ui/DataTable'
import type { Column } from '../../components/ui/DataTable'
import { EmptyState, Skeleton } from '../../components/ui/Feedback'
import { errorMessage } from '../../lib/api'
import { fetchDataset, fetchDatasets, fetchEvaluations, fetchImports } from '../../lib/datasets'
import type { DatasetDetail, FileSplitCount, ImportRun } from '../../lib/datasets'
import { formatDateTime } from '../../lib/format'
import EvaluationSection from './EvaluationSection'
import NerSection from './NerSection'
import RecordsSection from './RecordsSection'

type TabId = 'overview' | 'evaluation' | 'ner' | 'records' | 'imports'

const MATCHING_KINDS = ['exact', 'sweep', 'frozen', 'curve']

const STATUS_STYLES: Record<ImportRun['status'], string> = {
  running: 'bg-warn/15 text-warn',
  completed: 'bg-ok/15 text-ok',
  failed: 'bg-bad/15 text-bad',
}

function ImportStatusBadge({ status }: { status: ImportRun['status'] }) {
  return (
    <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium capitalize ${STATUS_STYLES[status]}`}>
      {status}
    </span>
  )
}

function CountList({ title, counts }: { title: string; counts: Record<string, number> }) {
  const entries = Object.entries(counts)
  return (
    <div>
      <h4 className="text-sm font-semibold">{title}</h4>
      {entries.length === 0 ? (
        <p className="mt-1 text-xs text-fg-muted">None</p>
      ) : (
        <dl className="mt-1 space-y-0.5 text-sm">
          {entries.map(([name, count]) => (
            <div key={name} className="flex justify-between gap-4">
              <dt className="capitalize text-fg-muted">{name.toLowerCase()}</dt>
              <dd>{count.toLocaleString()}</dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  )
}

const fileColumns: Column<FileSplitCount>[] = [
  { header: 'File', render: (row) => <span className="font-mono text-xs">{row.source_file}</span> },
  { header: 'Split', render: (row) => <span className="capitalize">{row.split ?? 'unassigned'}</span> },
  { header: 'Records', render: (row) => row.count.toLocaleString() },
]

function noteOf(run: ImportRun): ReactNode {
  const parts: string[] = []
  const present = run.details.already_present
  const added = run.details.evaluation_rows_inserted
  if (typeof present === 'number') parts.push(`already present: ${present.toLocaleString()}`)
  if (typeof added === 'number') parts.push(`evaluation rows added: ${added}`)
  if (run.failed_records > 0 && run.errors.length > 0) parts.push(`first error: ${JSON.stringify(run.errors[0])}`)
  return <span className="break-words text-xs text-fg-muted">{parts.join(' · ') || '—'}</span>
}

const importColumns: Column<ImportRun>[] = [
  { header: 'Started', render: (run) => formatDateTime(run.started_at) },
  { header: 'Status', render: (run) => <ImportStatusBadge status={run.status} /> },
  { header: 'Total', render: (run) => run.total_records.toLocaleString() },
  { header: 'Imported', render: (run) => run.imported_records.toLocaleString() },
  { header: 'Failed', render: (run) => run.failed_records.toLocaleString() },
  { header: 'Finished', render: (run) => (run.finished_at ? formatDateTime(run.finished_at) : '—') },
  { header: 'Notes', render: noteOf },
]

function Overview({ dataset }: { dataset: DatasetDetail }) {
  const unverified = dataset.license_note?.toLowerCase().includes('not verified') ?? false
  const secure = dataset.source_url?.startsWith('https://') ?? false
  const usage = dataset.usage
  const hasRecords = dataset.total_records > 0
  return (
    <div className="space-y-6">
      <Card className="space-y-3">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-lg font-semibold">{dataset.name}</h2>
          {dataset.is_synthetic && (
            <span className="rounded-full bg-indigo-accent/20 px-2.5 py-0.5 text-xs text-fg">Synthetic data</span>
          )}
        </div>
        {dataset.description && <p className="text-sm text-fg">{dataset.description}</p>}
        <dl className="grid gap-3 text-sm sm:grid-cols-2">
          <div>
            <dt className="text-fg-muted">Source</dt>
            <dd className="mt-0.5 break-words">
              {dataset.source_name}
              {dataset.source_url && secure && (
                <>
                  {' '}
                  <a
                    href={dataset.source_url}
                    target="_blank"
                    rel="noreferrer noopener"
                    className="text-cyan-accent hover:underline"
                  >
                    (documentation)
                  </a>
                </>
              )}
            </dd>
          </div>
          <div>
            <dt className="text-fg-muted">Licence</dt>
            <dd className={`mt-0.5 break-words ${unverified ? 'text-warn' : ''}`}>
              {dataset.license_note ?? 'Not recorded'}
            </dd>
          </div>
        </dl>
      </Card>

      {!hasRecords && (
        <p role="note" className="rounded-lg bg-ink-900 p-3 text-sm text-fg-muted">
          This dataset contributes evaluation results only. Its records are not stored in the database, so
          there is no record explorer and no import history. The original files stay outside Git.
        </p>
      )}

      {hasRecords && (
        <>
          <section aria-label="Counts" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard label="Records" value={dataset.total_records.toLocaleString()} icon={Database} />
            <StatCard
              label="Development split"
              value={(dataset.splits.development ?? 0).toLocaleString()}
              icon={Layers}
              hint="Used to choose settings"
            />
            <StatCard
              label="Test split"
              value={(dataset.splits.test ?? 0).toLocaleString()}
              icon={FlaskConical}
              hint="Scored once"
            />
            <StatCard
              label="Last import"
              value={dataset.last_import ? <span className="text-2xl capitalize">{dataset.last_import.status}</span> : '—'}
              icon={History}
              hint={
                dataset.last_import
                  ? `${dataset.last_import.imported_records.toLocaleString()} new, ${dataset.last_import.failed_records} failed`
                  : 'No import recorded'
              }
            />
          </section>

          <Card className="space-y-3">
            <h3 className="text-sm font-semibold">Records by file and split</h3>
            <DataTable
              caption="Records by file and split"
              columns={fileColumns}
              rows={dataset.by_file_and_split}
              rowKey={(row) => `${row.source_file}-${row.split ?? 'none'}`}
            />
          </Card>

          <Card className="space-y-4">
            <div>
              <h3 className="text-sm font-semibold">Used in your cases</h3>
              <p className="mt-1 text-xs text-fg-muted">Only cases you belong to are counted.</p>
            </div>
            {usage.evidence_items === 0 ? (
              <p className="text-sm text-fg-muted">
                No evidence from this dataset is in your cases yet. The make_demo_case script creates a demo
                case from a sample.
              </p>
            ) : (
              <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
                <div>
                  <h4 className="text-sm font-semibold">Evidence</h4>
                  <p className="mt-1 text-2xl font-semibold">{usage.evidence_items.toLocaleString()}</p>
                  <p className="text-xs text-fg-muted">in {usage.cases} case{usage.cases === 1 ? '' : 's'}</p>
                </div>
                <CountList title="Evidence by status" counts={usage.evidence_by_status} />
                <CountList title="Entities found, by type" counts={usage.mentions_by_type} />
                <CountList title="Suggestions, by status" counts={usage.candidate_links_by_status} />
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  )
}

function Imports({ datasetId }: { datasetId: string }) {
  const query = useQuery({ queryKey: ['dataset-imports', datasetId], queryFn: () => fetchImports(datasetId) })
  if (query.isError) {
    return (
      <Card role="alert" className="flex items-center justify-between gap-4">
        <p className="text-sm text-bad">{errorMessage(query.error, 'Could not load the import history.')}</p>
        <Button variant="secondary" onClick={() => void query.refetch()}>
          Try again
        </Button>
      </Card>
    )
  }
  return (
    <DataTable
      caption="Import history"
      columns={importColumns}
      rows={query.data ?? []}
      rowKey={(run) => run.id}
      loading={query.isPending}
      emptyTitle="No imports yet"
      emptyDescription="Run the import script to load the dataset."
    />
  )
}

export default function DatasetsPage() {
  const listQuery = useQuery({ queryKey: ['datasets'], queryFn: fetchDatasets })
  const [chosenId, setChosenId] = useState<string | null>(null)
  const [tab, setTab] = useState<TabId>('overview')

  const datasets = listQuery.data ?? []
  const datasetId = chosenId ?? datasets[0]?.id ?? null

  const detailQuery = useQuery({
    queryKey: ['dataset', datasetId],
    queryFn: () => fetchDataset(datasetId as string),
    enabled: datasetId !== null,
  })
  const dataset = detailQuery.data

  // The same query key as the evaluation tabs, so the data is fetched once and shared.
  const evaluationsQuery = useQuery({
    queryKey: ['dataset-evaluations', datasetId],
    queryFn: () => fetchEvaluations(datasetId as string),
    enabled: datasetId !== null,
  })
  const evaluationRows = evaluationsQuery.data?.items ?? []
  const hasMatching = evaluationRows.some((row) => MATCHING_KINDS.includes(row.details.kind ?? ''))
  const hasNer = evaluationRows.some((row) => row.details.kind === 'ner')

  // Only the sections this dataset actually has are offered.
  const tabs: { id: TabId; label: string }[] = [
    { id: 'overview', label: 'Overview' },
    ...(hasMatching ? [{ id: 'evaluation' as const, label: 'Matching evaluation' }] : []),
    ...(hasNer ? [{ id: 'ner' as const, label: 'NER evaluation' }] : []),
    ...(dataset && dataset.total_records > 0 ? [{ id: 'records' as const, label: 'Records' }] : []),
    ...(dataset?.last_import ? [{ id: 'imports' as const, label: 'Import history' }] : []),
  ]
  const activeTab: TabId = tabs.some((item) => item.id === tab) ? tab : 'overview'

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Dataset management</h1>
        <p className="mt-1 text-sm text-fg-muted">
          Where the data comes from, how it was processed, and how well extraction and matching perform on it.
        </p>
      </div>

      {listQuery.isPending && (
        <div className="space-y-3" aria-busy="true">
          <Skeleton className="h-10 w-1/3" />
          <Skeleton className="h-48 w-full" />
        </div>
      )}

      {listQuery.isError && (
        <Card role="alert" className="flex items-center justify-between gap-4">
          <p className="text-sm text-bad">{errorMessage(listQuery.error, 'Could not load the datasets.')}</p>
          <Button variant="secondary" onClick={() => void listQuery.refetch()}>
            Try again
          </Button>
        </Card>
      )}

      {listQuery.isSuccess && datasets.length === 0 && (
        <EmptyState
          icon={Database}
          title="No dataset imported yet"
          description="Run the import script (python -m scripts.import_febrl4) to load the Febrl4 benchmark."
        />
      )}

      {datasets.length > 1 && (
        <div className="space-y-1.5">
          <label htmlFor="dataset-choice" className="block text-sm font-medium">
            Dataset
          </label>
          <select
            id="dataset-choice"
            value={datasetId ?? ''}
            onChange={(event) => setChosenId(event.target.value)}
            className="rounded-lg border border-line bg-ink-900 px-3 py-2 text-sm text-fg focus:outline-2 focus:outline-cyan-accent"
          >
            {datasets.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </div>
      )}

      {datasetId !== null && (
        <>
          <div role="tablist" aria-label="Dataset sections" className="flex flex-wrap gap-2 border-b border-line">
            {tabs.map((item) => (
              <button
                key={item.id}
                type="button"
                role="tab"
                id={`tab-${item.id}`}
                aria-selected={activeTab === item.id}
                aria-controls="dataset-panel"
                onClick={() => setTab(item.id)}
                className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium transition ${
                  activeTab === item.id
                    ? 'border-cyan-accent text-fg'
                    : 'border-transparent text-fg-muted hover:text-fg'
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>

          <div role="tabpanel" id="dataset-panel" aria-labelledby={`tab-${activeTab}`} className="space-y-6">
            {detailQuery.isPending && (
              <div className="space-y-3" aria-busy="true">
                <Skeleton className="h-40 w-full" />
                <Skeleton className="h-24 w-full" />
              </div>
            )}
            {detailQuery.isError && (
              <Card role="alert" className="flex items-center justify-between gap-4">
                <p className="text-sm text-bad">{errorMessage(detailQuery.error, 'Could not load this dataset.')}</p>
                <Button variant="secondary" onClick={() => void detailQuery.refetch()}>
                  Try again
                </Button>
              </Card>
            )}
            {dataset && activeTab === 'overview' && <Overview dataset={dataset} />}
            {dataset && activeTab === 'evaluation' && <EvaluationSection datasetId={dataset.id} />}
            {dataset && activeTab === 'ner' && (
              <NerSection rows={evaluationRows} note={evaluationsQuery.data?.note} />
            )}
            {dataset && activeTab === 'records' && (
              <RecordsSection
                datasetId={dataset.id}
                files={Array.from(new Set(dataset.by_file_and_split.map((row) => row.source_file)))}
              />
            )}
            {dataset && activeTab === 'imports' && <Imports datasetId={dataset.id} />}
          </div>
        </>
      )}
    </div>
  )
}