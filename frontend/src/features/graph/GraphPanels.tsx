import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { Card } from '../../components/ui/Card'
import { Skeleton } from '../../components/ui/Feedback'
import { errorMessage } from '../../lib/api'
import { ENTITY_TYPE_LABELS } from '../../lib/evidence'
import type { EntityType } from '../../lib/evidence'
import { formatDateTime } from '../../lib/format'
import { fetchEntity } from '../../lib/graph'
import type { GraphEdge, GraphNode } from '../../lib/graph'
import { EDGE_STYLES, NODE_COLORS } from './graphStyle'

const percent = (value: number) => `${Math.round(value * 100)}%`

const EDGE_EXPLANATIONS = {
  confirmed:
    'An analyst accepted this link, recording the judgement that the two records refer to the same ' +
    'thing. It is a human decision, not an automatic merge.',
  suggested:
    'A pending suggestion. No analyst has decided yet, so this is NOT a confirmed link and must not ' +
    'be treated as a fact.',
  rejected: 'An analyst rejected this suggestion.',
  co_mention:
    'Both records appear in the same evidence. This shows they were mentioned together. It does not ' +
    'show that they are related.',
}

export function GraphLegend() {
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <div>
        <h3 className="text-sm font-semibold">Records</h3>
        <ul className="mt-2 space-y-1 text-xs text-fg-muted">
          {(Object.keys(ENTITY_TYPE_LABELS) as EntityType[]).map((type) => (
            <li key={type} className="flex items-center gap-2">
              <span
                aria-hidden="true"
                className="inline-block h-3 w-3 rounded-full"
                style={{ backgroundColor: NODE_COLORS[type] }}
              />
              {ENTITY_TYPE_LABELS[type]}
            </li>
          ))}
          <li className="flex items-center gap-2">
            <span
              aria-hidden="true"
              className="inline-block h-3 w-3 rounded-full border-2 border-white bg-ink-700"
            />
            Joined to others by confirmed links
          </li>
          <li>Bigger means mentioned more often.</li>
        </ul>
      </div>
      <div>
        <h3 className="text-sm font-semibold">Lines</h3>
        <ul className="mt-2 space-y-1 text-xs text-fg-muted">
          {Object.values(EDGE_STYLES).map((style) => (
            <li key={style.label} className="flex items-center gap-2">
              <svg width="28" height="8" aria-hidden="true">
                <line
                  x1="0"
                  y1="4"
                  x2="28"
                  y2="4"
                  stroke={style.color}
                  strokeWidth={Math.max(1.5, style.width)}
                  strokeDasharray={style.dash ? style.dash.join(' ') : undefined}
                />
              </svg>
              <span>
                <span className="text-fg">{style.label}</span>: {style.description}
              </span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}

interface NodePanelProps {
  caseId: string
  node: GraphNode
  edges: GraphEdge[]
  nodesById: Map<string, GraphNode>
  onSelectEdge: (edgeId: string) => void
}

export function NodePanel({ caseId, node, edges, nodesById, onSelectEdge }: NodePanelProps) {
  const query = useQuery({
    queryKey: ['entity', caseId, node.id],
    queryFn: () => fetchEntity(caseId, node.id),
  })
  const connected = edges.filter((edge) => edge.source === node.id || edge.target === node.id)

  return (
    <Card className="space-y-4">
      <div>
        <p className="flex items-center gap-2 text-xs text-fg-muted">
          <span
            aria-hidden="true"
            className="inline-block h-3 w-3 rounded-full"
            style={{ backgroundColor: NODE_COLORS[node.entity_type] }}
          />
          {ENTITY_TYPE_LABELS[node.entity_type]}
        </p>
        <h2 className="mt-1 break-words text-lg font-semibold">{node.label}</h2>
        <p className="mt-1 break-all font-mono text-xs text-fg-muted">{node.normalized_value}</p>
      </div>

      <dl className="grid grid-cols-2 gap-3 text-sm">
        <div>
          <dt className="text-fg-muted">Mentions</dt>
          <dd>{node.mention_count}</dd>
        </div>
        <div>
          <dt className="text-fg-muted">Evidence items</dt>
          <dd>{node.evidence_count}</dd>
        </div>
        <div className="col-span-2">
          <dt className="text-fg-muted">Confirmed links</dt>
          <dd>
            {node.confirmed_links === 0
              ? 'None'
              : `${node.confirmed_links} (group ${node.group}: records an analyst joined together)`}
          </dd>
        </div>
      </dl>

      <section>
        <h3 className="text-sm font-semibold">Connections</h3>
        {connected.length === 0 ? (
          <p className="mt-2 text-xs text-fg-muted">No lines are shown for this record.</p>
        ) : (
          <ul className="mt-2 space-y-1">
            {connected.map((edge) => {
              const otherId = edge.source === node.id ? edge.target : edge.source
              const other = nodesById.get(otherId)
              return (
                <li key={edge.id}>
                  <button
                    type="button"
                    onClick={() => onSelectEdge(edge.id)}
                    className="w-full rounded-lg bg-ink-900 px-3 py-2 text-left text-xs hover:bg-ink-700"
                  >
                    <span className="text-fg-muted">{EDGE_STYLES[edge.kind].label}</span>
                    <span className="block break-words text-sm text-fg">{other?.label ?? 'Unknown record'}</span>
                  </button>
                </li>
              )
            })}
          </ul>
        )}
      </section>

      <section>
        <h3 className="text-sm font-semibold">Where it appears</h3>
        {query.isPending && <Skeleton className="mt-2 h-16 w-full" />}
        {query.isError && (
          <p role="alert" className="mt-2 text-xs text-bad">
            {errorMessage(query.error, 'Could not load the evidence.')}
          </p>
        )}
        {query.data && (
          <ul className="mt-2 space-y-2 text-sm">
            {query.data.sources.map((source, index) => (
              <li key={`${source.evidence_id}-${index}`} className="rounded-lg bg-ink-900 p-3">
                <Link
                  to={`/cases/${caseId}/evidence/${source.evidence_id}`}
                  className="font-medium text-cyan-accent hover:underline"
                >
                  {source.evidence_title}
                </Link>
                <p className="mt-1 break-words text-fg">&ldquo;{source.surface_text}&rdquo;</p>
              </li>
            ))}
            {query.data.sources_truncated && (
              <li className="text-xs text-fg-muted">Only the first {query.data.sources.length} are shown.</li>
            )}
          </ul>
        )}
      </section>
    </Card>
  )
}

interface EdgePanelProps {
  caseId: string
  edge: GraphEdge
  nodesById: Map<string, GraphNode>
}

export function EdgePanel({ caseId, edge, nodesById }: EdgePanelProps) {
  const style = EDGE_STYLES[edge.kind]
  const first = nodesById.get(edge.source)
  const second = nodesById.get(edge.target)
  const isCoMention = edge.kind === 'co_mention'

  const firstQuery = useQuery({
    queryKey: ['entity', caseId, edge.source],
    queryFn: () => fetchEntity(caseId, edge.source),
    enabled: isCoMention,
  })
  const secondQuery = useQuery({
    queryKey: ['entity', caseId, edge.target],
    queryFn: () => fetchEntity(caseId, edge.target),
    enabled: isCoMention,
  })
  const titles = new Map<string, string>()
  for (const source of [...(firstQuery.data?.sources ?? []), ...(secondQuery.data?.sources ?? [])]) {
    titles.set(source.evidence_id, source.evidence_title)
  }

  return (
    <Card className="space-y-4">
      <div>
        <p className="flex items-center gap-2 text-xs text-fg-muted">
          <svg width="28" height="8" aria-hidden="true">
            <line
              x1="0"
              y1="4"
              x2="28"
              y2="4"
              stroke={style.color}
              strokeWidth={Math.max(1.5, style.width)}
              strokeDasharray={style.dash ? style.dash.join(' ') : undefined}
            />
          </svg>
          {style.label}
        </p>
        <h2 className="mt-1 text-lg font-semibold">Link between two records</h2>
      </div>

      <ul className="space-y-1 text-sm">
        <li className="break-words rounded-lg bg-ink-900 px-3 py-2">{first?.label ?? 'Unknown record'}</li>
        <li className="break-words rounded-lg bg-ink-900 px-3 py-2">{second?.label ?? 'Unknown record'}</li>
      </ul>

      <p
        role="note"
        className={`rounded-lg bg-ink-900 p-3 text-sm ${edge.kind === 'suggested' ? 'text-warn' : 'text-fg-muted'}`}
      >
        {EDGE_EXPLANATIONS[edge.kind]}
      </p>

      {edge.score !== null && (
        <p className="text-sm">
          String similarity: <span className="font-semibold">{percent(edge.score)}</span>
          <span className="block text-xs text-fg-muted">
            This is how alike the text is, not the chance that the two are the same.
          </span>
        </p>
      )}

      {edge.decided_at && (
        <p className="text-xs text-fg-muted">Decided on {formatDateTime(edge.decided_at)}.</p>
      )}
      {edge.note && (
        <p className="whitespace-pre-wrap break-words rounded-lg bg-ink-900 p-3 text-sm">{edge.note}</p>
      )}

      {edge.candidate_id && (
        <Link
          to={`/cases/${caseId}/review?candidate=${edge.candidate_id}`}
          className="inline-block text-sm font-medium text-cyan-accent hover:underline"
        >
          Open in the Review Center
        </Link>
      )}

      {isCoMention && (
        <section>
          <h3 className="text-sm font-semibold">
            Together in {edge.weight} evidence item{edge.weight === 1 ? '' : 's'}
          </h3>
          <ul className="mt-2 space-y-1 text-sm">
            {edge.evidence_ids.map((evidenceId) => (
              <li key={evidenceId}>
                <Link
                  to={`/cases/${caseId}/evidence/${evidenceId}`}
                  className="text-cyan-accent hover:underline"
                >
                  {titles.get(evidenceId) ?? 'Evidence item'}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </Card>
  )
}