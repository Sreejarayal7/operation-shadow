import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import axios from 'axios'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import ForceGraph2D from 'react-force-graph-2d'
import type { ForceGraphMethods } from 'react-force-graph-2d'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, FolderX, Maximize2, Network } from 'lucide-react'
import Button from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { EmptyState, Skeleton } from '../../components/ui/Feedback'
import { errorMessage } from '../../lib/api'
import { fetchCase } from '../../lib/cases'
import { ENTITY_TYPE_LABELS } from '../../lib/evidence'
import type { EntityType } from '../../lib/evidence'
import { fetchGraph } from '../../lib/graph'
import type { GraphEdgeKind, GraphNode } from '../../lib/graph'
import { StatusBadge } from '../cases/CasesPage'
import { EdgePanel, GraphLegend, NodePanel } from './GraphPanels'
import { EDGE_STYLES, NODE_COLORS, escapeHtml } from './graphStyle'

const ALL_TYPES = Object.keys(ENTITY_TYPE_LABELS) as EntityType[]
const FIELD_CLASS =
  'rounded-lg border border-line bg-ink-900 px-3 py-2 text-sm text-fg focus:outline-2 focus:outline-cyan-accent'

interface RenderNode extends GraphNode {
  x?: number
  y?: number
}

interface RenderLink {
  id: string
  source: string
  target: string
  kind: GraphEdgeKind
}

const asNode = (node: object) => node as RenderNode
const asLink = (link: object) => link as RenderLink

function nodeRadius(node: RenderNode): number {
  return Math.min(14, 4 + Math.sqrt(node.mention_count) * 2)
}

function shorten(label: string): string {
  return label.length > 28 ? `${label.slice(0, 27)}…` : label
}

export default function GraphPage() {
  const { caseId = '' } = useParams()

  const [selectedTypes, setSelectedTypes] = useState<EntityType[]>(ALL_TYPES)
  const [showSuggestions, setShowSuggestions] = useState(true)
  const [showCoMentions, setShowCoMentions] = useState(true)
  const [maxNodes, setMaxNodes] = useState(300)
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null)
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null)

  const caseQuery = useQuery({
    queryKey: ['case', caseId],
    queryFn: () => fetchCase(caseId),
    enabled: caseId !== '',
  })

  const graphQuery = useQuery({
    queryKey: [
      'graph',
      caseId,
      { types: selectedTypes.join(','), showSuggestions, showCoMentions, maxNodes },
    ],
    queryFn: () =>
      fetchGraph(caseId, {
        types: selectedTypes.length === ALL_TYPES.length ? undefined : selectedTypes,
        include_suggestions: showSuggestions,
        include_cooccurrence: showCoMentions,
        max_nodes: maxNodes,
      }),
    enabled: caseId !== '' && caseQuery.isSuccess && selectedTypes.length > 0,
    placeholderData: keepPreviousData,
    staleTime: 0, // decisions in the Review Center change the graph, so always check again
  })

  const data = graphQuery.data
  const nodesById = useMemo(
    () => new Map((data?.nodes ?? []).map((node) => [node.id, node])),
    [data],
  )
  const selectedNode = selectedNodeId ? nodesById.get(selectedNodeId) : undefined
  const selectedEdge = selectedEdgeId ? data?.edges.find((edge) => edge.id === selectedEdgeId) : undefined

  // The graph library changes the objects it is given, so it gets copies.
  const graphData = useMemo(
    () => ({
      nodes: (data?.nodes ?? []).map((node): RenderNode => ({ ...node })),
      links: (data?.edges ?? []).map(
        (edge): RenderLink => ({ id: edge.id, source: edge.source, target: edge.target, kind: edge.kind }),
      ),
    }),
    [data],
  )

  const ready = caseQuery.data !== undefined
  const containerRef = useRef<HTMLDivElement>(null)
  const [size, setSize] = useState({ width: 600, height: 480 })
  useEffect(() => {
    const element = containerRef.current
    if (!element) return
    const observer = new ResizeObserver((entries) => {
      const rect = entries[0].contentRect
      setSize({ width: Math.max(200, Math.floor(rect.width)), height: Math.max(300, Math.floor(rect.height)) })
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [ready])

  const graphRef = useRef<ForceGraphMethods | undefined>(undefined)
  const fittedFor = useRef<unknown>(null)
  const handleEngineStop = useCallback(() => {
    // Fit the view once per set of data, so dragging a node does not reset the zoom.
    if (fittedFor.current === graphData) return
    fittedFor.current = graphData
    graphRef.current?.zoomToFit(400, 40)
  }, [graphData])

  const drawNode = useCallback(
    (raw: object, ctx: CanvasRenderingContext2D, scale: number) => {
      const node = asNode(raw)
      const x = node.x ?? 0
      const y = node.y ?? 0
      const radius = nodeRadius(node)

      ctx.beginPath()
      ctx.arc(x, y, radius, 0, 2 * Math.PI)
      ctx.fillStyle = NODE_COLORS[node.entity_type]
      ctx.fill()
      if (node.group !== null) {
        ctx.lineWidth = 2 / scale
        ctx.strokeStyle = '#ffffff'
        ctx.stroke()
      }
      if (node.id === selectedNodeId) {
        ctx.beginPath()
        ctx.arc(x, y, radius + 4 / scale, 0, 2 * Math.PI)
        ctx.lineWidth = 2 / scale
        ctx.strokeStyle = '#22d3ee'
        ctx.stroke()
      }
      if (scale >= 1.3 || node.id === selectedNodeId) {
        ctx.font = `${12 / scale}px sans-serif`
        ctx.textAlign = 'center'
        ctx.textBaseline = 'top'
        ctx.fillStyle = '#e6ebf5'
        ctx.fillText(shorten(node.label), x, y + radius + 3 / scale)
      }
    },
    [selectedNodeId],
  )

  const paintPointerArea = useCallback((raw: object, color: string, ctx: CanvasRenderingContext2D) => {
    const node = asNode(raw)
    ctx.fillStyle = color
    ctx.beginPath()
    ctx.arc(node.x ?? 0, node.y ?? 0, nodeRadius(node) + 3, 0, 2 * Math.PI)
    ctx.fill()
  }, [])

  function toggleType(type: EntityType) {
    setSelectedTypes((current) =>
      current.includes(type) ? current.filter((value) => value !== type) : [...current, type],
    )
  }

  const notFound =
    axios.isAxiosError(caseQuery.error) &&
    (caseQuery.error.response?.status === 404 || caseQuery.error.response?.status === 422)
  const item = caseQuery.data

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
              <h1 className="text-2xl font-semibold">Relationship graph</h1>
              <StatusBadge status={item.status} />
            </div>
            <p className="mt-1 text-sm text-fg-muted">
              {item.title} · <span className="font-mono">{item.case_code}</span>
            </p>
          </div>

          <p role="note" className="rounded-lg bg-ink-900 p-3 text-sm text-fg-muted">
            Only solid white lines are confirmed by an analyst. Dashed amber lines are pending
            suggestions and are not facts. Thin blue lines only show that two records were mentioned
            in the same evidence.
          </p>

          <Card className="space-y-4">
            <fieldset>
              <legend className="text-sm font-medium">Record types</legend>
              <div className="mt-2 flex flex-wrap gap-4">
                {ALL_TYPES.map((type) => (
                  <label key={type} className="flex items-center gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={selectedTypes.includes(type)}
                      onChange={() => toggleType(type)}
                    />
                    <span
                      aria-hidden="true"
                      className="inline-block h-3 w-3 rounded-full"
                      style={{ backgroundColor: NODE_COLORS[type] }}
                    />
                    {ENTITY_TYPE_LABELS[type]}
                  </label>
                ))}
              </div>
            </fieldset>
            <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={showSuggestions}
                  onChange={(event) => setShowSuggestions(event.target.checked)}
                />
                Show suggestions (pending and rejected)
              </label>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={showCoMentions}
                  onChange={(event) => setShowCoMentions(event.target.checked)}
                />
                Show &ldquo;mentioned together&rdquo; lines
              </label>
              <label className="flex items-center gap-2 text-sm">
                Most records shown
                <select
                  value={maxNodes}
                  onChange={(event) => setMaxNodes(Number(event.target.value))}
                  className={FIELD_CLASS}
                >
                  <option value={100}>100</option>
                  <option value={300}>300</option>
                  <option value={1000}>1000</option>
                </select>
              </label>
              <Button variant="secondary" onClick={() => graphRef.current?.zoomToFit(400, 40)}>
                <Maximize2 className="h-4 w-4" aria-hidden="true" />
                Fit to view
              </Button>
            </div>
          </Card>

          {selectedTypes.length === 0 && (
            <p role="status" className="rounded-lg bg-ink-900 p-3 text-sm text-warn">
              Select at least one record type.
            </p>
          )}
          {data?.truncated && (
            <p role="status" className="rounded-lg bg-ink-900 p-3 text-sm text-warn">
              Showing {data.shown_nodes} of {data.total_nodes} records (the best connected). Choose
              fewer types or raise the limit to see more.
            </p>
          )}
          {data && data.skipped_evidence > 0 && (
            <p role="status" className="rounded-lg bg-ink-900 p-3 text-xs text-fg-muted">
              {data.skipped_evidence} evidence item(s) mention too many records to draw
              &ldquo;mentioned together&rdquo; lines for them.
            </p>
          )}
          {graphQuery.isError && !data && (
            <Card role="alert" className="flex items-center justify-between gap-4">
              <p className="text-sm text-bad">{errorMessage(graphQuery.error, 'Could not load the graph.')}</p>
              <Button variant="secondary" onClick={() => void graphQuery.refetch()}>
                Try again
              </Button>
            </Card>
          )}

          <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
            <div className="space-y-4">
              <div
                ref={containerRef}
                className="relative h-[60vh] min-h-[26rem] overflow-hidden rounded-2xl border border-line bg-ink-900"
              >
                {graphQuery.isPending && selectedTypes.length > 0 && (
                  <Skeleton className="absolute inset-4 h-auto" />
                )}
                {data && data.nodes.length === 0 && (
                  <div className="absolute inset-0 flex items-center justify-center p-6">
                    <EmptyState
                      icon={Network}
                      title="Nothing to show"
                      description="Add evidence and wait until it is processed, or change the filters."
                    />
                  </div>
                )}
                {data && data.nodes.length > 0 && (
                  <ForceGraph2D
                    ref={graphRef}
                    width={size.width}
                    height={size.height}
                    graphData={graphData}
                    backgroundColor="rgba(0,0,0,0)"
                    nodeLabel={(node) => {
                      const value = asNode(node)
                      return `${escapeHtml(value.label)} (${ENTITY_TYPE_LABELS[value.entity_type]})`
                    }}
                    nodeCanvasObject={drawNode}
                    nodePointerAreaPaint={paintPointerArea}
                    linkColor={(link) => EDGE_STYLES[asLink(link).kind].color}
                    linkWidth={(link) => EDGE_STYLES[asLink(link).kind].width}
                    linkLineDash={(link) => EDGE_STYLES[asLink(link).kind].dash}
                    linkLabel={(link) => escapeHtml(EDGE_STYLES[asLink(link).kind].label)}
                    linkHoverPrecision={6}
                    cooldownTicks={120}
                    onEngineStop={handleEngineStop}
                    onNodeClick={(node) => {
                      setSelectedNodeId(asNode(node).id)
                      setSelectedEdgeId(null)
                    }}
                    onLinkClick={(link) => {
                      setSelectedEdgeId(asLink(link).id)
                      setSelectedNodeId(null)
                    }}
                    onBackgroundClick={() => {
                      setSelectedNodeId(null)
                      setSelectedEdgeId(null)
                    }}
                  />
                )}
              </div>
              <Card>
                <GraphLegend />
              </Card>
            </div>

            <aside aria-label="Details" className="space-y-4">
              {selectedNode && data && (
                <NodePanel
                  key={selectedNode.id}
                  caseId={caseId}
                  node={selectedNode}
                  edges={data.edges}
                  nodesById={nodesById}
                  onSelectEdge={(edgeId) => {
                    setSelectedEdgeId(edgeId)
                    setSelectedNodeId(null)
                  }}
                />
              )}
              {selectedEdge && (
                <EdgePanel key={selectedEdge.id} caseId={caseId} edge={selectedEdge} nodesById={nodesById} />
              )}
              {!selectedNode && !selectedEdge && (
                <EmptyState
                  icon={Network}
                  title="Select a record or a line"
                  description="Click one in the graph, or choose from the list below."
                />
              )}

              {data && data.nodes.length > 0 && (
                <details className="rounded-2xl border border-line bg-ink-800/70 p-4">
                  <summary className="cursor-pointer text-sm font-medium">
                    List of records ({data.nodes.length})
                  </summary>
                  <ul className="mt-3 max-h-72 space-y-1 overflow-y-auto">
                    {data.nodes.map((node) => (
                      <li key={node.id}>
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedNodeId(node.id)
                            setSelectedEdgeId(null)
                          }}
                          className="w-full rounded-lg px-3 py-2 text-left text-sm hover:bg-ink-700"
                        >
                          <span className="text-xs text-fg-muted">{ENTITY_TYPE_LABELS[node.entity_type]}</span>
                          <span className="block break-words">{node.label}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </aside>
          </div>
        </>
      )}
    </div>
  )
}