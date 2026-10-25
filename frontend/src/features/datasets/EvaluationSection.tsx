import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import Button from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import DataTable from '../../components/ui/DataTable'
import type { Column } from '../../components/ui/DataTable'
import { Skeleton } from '../../components/ui/Feedback'
import { errorMessage } from '../../lib/api'
import { fetchEvaluations } from '../../lib/datasets'
import type { EvaluationRow } from '../../lib/datasets'

type Split = 'development' | 'test'
const METHODS = ['full weighted engine', 'fuzzy name only'] as const

const SPLIT_LABELS: Record<Split, string> = {
  development: 'Development split (used to choose the settings)',
  test: 'Test split (scored once, with settings fixed beforehand)',
}

const fmt = (value: number) => value.toFixed(4)

const resultColumns: Column<EvaluationRow>[] = [
  { header: 'Method', render: (row) => <span className="break-words">{row.method}</span> },
  { header: 'TP', render: (row) => row.metrics.tp.toLocaleString() },
  { header: 'FP', render: (row) => row.metrics.fp.toLocaleString() },
  { header: 'FN', render: (row) => row.metrics.fn.toLocaleString() },
  { header: 'TN', render: (row) => row.metrics.tn.toLocaleString() },
  { header: 'Precision', render: (row) => fmt(row.metrics.precision) },
  { header: 'Recall', render: (row) => fmt(row.metrics.recall) },
  { header: 'F1', render: (row) => <span className="font-semibold">{fmt(row.metrics.f1)}</span> },
]

interface CurvePoint {
  threshold: number
  Precision: number
  Recall: number
  F1: number
}

const curveColumns: Column<CurvePoint>[] = [
  { header: 'Threshold', render: (point) => point.threshold.toFixed(2) },
  { header: 'Precision', render: (point) => fmt(point.Precision) },
  { header: 'Recall', render: (point) => fmt(point.Recall) },
  { header: 'F1', render: (point) => fmt(point.F1) },
]

const isCurveRow = (row: EvaluationRow) => row.details.kind === 'sweep' || row.details.kind === 'curve'

export default function EvaluationSection({ datasetId }: { datasetId: string }) {
  const query = useQuery({
    queryKey: ['dataset-evaluations', datasetId],
    queryFn: () => fetchEvaluations(datasetId),
  })
  const [split, setSplit] = useState<Split>('development')
  const [method, setMethod] = useState<(typeof METHODS)[number]>('full weighted engine')

  const rows = useMemo(() => query.data?.items ?? [], [query.data])

  const curve = useMemo<CurvePoint[]>(
    () =>
      rows
        .filter(
          (row) =>
            row.split === split &&
            isCurveRow(row) &&
            row.threshold !== null &&
            row.method.startsWith(`${method} @ `),
        )
        .sort((a, b) => (a.threshold ?? 0) - (b.threshold ?? 0))
        .map((row) => ({
          threshold: row.threshold as number,
          Precision: row.metrics.precision,
          Recall: row.metrics.recall,
          F1: row.metrics.f1,
        })),
    [rows, split, method],
  )

  const developmentTable = useMemo(() => {
    const exact = rows.filter((row) => row.split === 'development' && row.details.kind === 'exact')
    const best = METHODS.flatMap((name) => {
      const sweep = rows.filter(
        (row) => row.split === 'development' && row.details.kind === 'sweep' && row.method.startsWith(`${name} @ `),
      )
      const top = sweep.reduce<EvaluationRow | null>(
        (winner, row) => (winner === null || row.metrics.f1 > winner.metrics.f1 ? row : winner),
        null,
      )
      return top ? [{ ...top, method: `${name} (best F1 at ${top.threshold?.toFixed(2)})` }] : []
    })
    return [...exact, ...best]
  }, [rows])

  const testTable = useMemo(
    () =>
      rows.filter(
        (row) => row.split === 'test' && (row.details.kind === 'exact' || row.details.kind === 'frozen'),
      ),
    [rows],
  )

  const provenance = (which: Split) => rows.find((row) => row.split === which)

  if (query.isPending) {
    return (
      <div className="space-y-3" aria-busy="true">
        <Skeleton className="h-64 w-full" />
        <Skeleton className="h-32 w-full" />
      </div>
    )
  }

  if (query.isError) {
    return (
      <Card role="alert" className="flex items-center justify-between gap-4">
        <p className="text-sm text-bad">{errorMessage(query.error, 'Could not load the evaluation results.')}</p>
        <Button variant="secondary" onClick={() => void query.refetch()}>
          Try again
        </Button>
      </Card>
    )
  }

  if (rows.length === 0) {
    return (
      <Card>
        <p className="text-sm text-fg-muted">
          No evaluation results are stored for this dataset yet. Run the evaluation scripts, then the
          import script, which stores their results.
        </p>
      </Card>
    )
  }

  return (
    <div className="space-y-6">
      <p role="note" className="rounded-lg bg-ink-900 p-3 text-sm text-fg-muted">
        {query.data?.note}
      </p>

      <Card className="space-y-4">
        <div className="flex flex-wrap items-end gap-4">
          <div className="space-y-1.5">
            <label htmlFor="eval-split" className="block text-sm font-medium">
              Split
            </label>
            <select
              id="eval-split"
              value={split}
              onChange={(event) => setSplit(event.target.value as Split)}
              className="rounded-lg border border-line bg-ink-900 px-3 py-2 text-sm text-fg focus:outline-2 focus:outline-cyan-accent"
            >
              <option value="development">Development</option>
              <option value="test">Test</option>
            </select>
          </div>
          <div className="space-y-1.5">
            <label htmlFor="eval-method" className="block text-sm font-medium">
              Method
            </label>
            <select
              id="eval-method"
              value={method}
              onChange={(event) => setMethod(event.target.value as (typeof METHODS)[number])}
              className="rounded-lg border border-line bg-ink-900 px-3 py-2 text-sm text-fg focus:outline-2 focus:outline-cyan-accent"
            >
              {METHODS.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </div>
        </div>

        <h3 className="text-sm font-semibold">Precision, recall and F1 by threshold: {SPLIT_LABELS[split]}</h3>
        {split === 'test' && (
          <p className="text-xs text-warn">
            This curve is for illustration only. No setting was chosen from it. The settings were fixed
            on the development split before the test split was scored.
          </p>
        )}
        {curve.length === 0 ? (
          <p className="text-sm text-fg-muted">No curve is stored for this choice.</p>
        ) : (
          <>
            <div className="h-72 w-full" role="img" aria-label="Line chart of precision, recall and F1 against the threshold">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={curve} margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
                  <CartesianGrid stroke="#233152" strokeDasharray="3 3" />
                  <XAxis
                    dataKey="threshold"
                    stroke="#93a0bd"
                    tickFormatter={(value: number) => value.toFixed(2)}
                    label={{ value: 'Threshold', position: 'insideBottom', offset: -2, fill: '#93a0bd' }}
                  />
                  <YAxis domain={[0, 1]} stroke="#93a0bd" tickFormatter={(value: number) => value.toFixed(1)} />
                  <Tooltip
                    contentStyle={{ background: '#101a30', border: '1px solid #233152', color: '#e6ebf5' }}
                    formatter={(value) => (typeof value === 'number' ? value.toFixed(4) : String(value))}
                    labelFormatter={(value) => `Threshold ${Number(value).toFixed(2)}`}
                  />
                  <Legend />
                  <Line type="monotone" dataKey="Precision" stroke="#22d3ee" strokeWidth={2} dot />
                  <Line type="monotone" dataKey="Recall" stroke="#818cf8" strokeWidth={2} dot />
                  <Line type="monotone" dataKey="F1" stroke="#fbbf24" strokeWidth={2} dot />
                </LineChart>
              </ResponsiveContainer>
            </div>
            <details>
              <summary className="cursor-pointer text-sm font-medium">Show the numbers behind the chart</summary>
              <div className="mt-3">
                <DataTable caption="Chart values" columns={curveColumns} rows={curve} rowKey={(point) => String(point.threshold)} />
              </div>
            </details>
          </>
        )}
      </Card>

      <Card className="space-y-3">
        <h3 className="text-sm font-semibold">{SPLIT_LABELS.test}</h3>
        <p className="text-xs text-fg-muted">
          Three settings were fixed before testing: the app&rsquo;s default threshold, the best threshold
          found on the development split, and the best name-only threshold.
        </p>
        <DataTable caption="Test split results" columns={resultColumns} rows={testTable} rowKey={(row) => row.id} />
      </Card>

      <Card className="space-y-3">
        <h3 className="text-sm font-semibold">{SPLIT_LABELS.development}</h3>
        <DataTable
          caption="Development split results"
          columns={resultColumns}
          rows={developmentTable}
          rowKey={(row) => row.id}
        />
      </Card>

      <Card className="space-y-3">
        <h3 className="text-sm font-semibold">Where these numbers come from</h3>
        <dl className="grid gap-4 text-sm sm:grid-cols-2">
          {(['development', 'test'] as const).map((which) => {
            const row = provenance(which)
            return (
              <div key={which}>
                <dt className="capitalize text-fg-muted">{which} split</dt>
                {row ? (
                  <dd className="mt-1 space-y-1">
                    <p className="break-all font-mono text-xs">{row.result_file}</p>
                    <p className="break-all font-mono text-xs text-fg-muted" title={row.result_sha256}>
                      SHA-256 {row.result_sha256.slice(0, 16)}…
                    </p>
                    <p className="text-xs text-fg-muted">
                      Matching settings version: {row.details.engine_config_version ?? 'not recorded'}
                    </p>
                  </dd>
                ) : (
                  <dd className="mt-1 text-xs text-fg-muted">No results stored.</dd>
                )}
              </div>
            )
          })}
        </dl>
      </Card>
    </div>
  )
}