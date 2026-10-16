import type { GraphEdgeKind } from '../../lib/graph'
import type { EntityType } from '../../lib/evidence'

export const NODE_COLORS: Record<EntityType, string> = {
  PERSON: '#818cf8',
  LOCATION: '#22d3ee',
  ORG: '#fbbf24',
  PHONE: '#34d399',
  VEHICLE: '#f87171',
}

export interface EdgeStyle {
  color: string
  width: number
  dash: number[] | null
  label: string
  description: string
}

export const EDGE_STYLES: Record<GraphEdgeKind, EdgeStyle> = {
  confirmed: {
    color: '#e6ebf5',
    width: 3,
    dash: null,
    label: 'Confirmed link',
    description: 'Accepted by an analyst',
  },
  suggested: {
    color: '#fbbf24',
    width: 1.5,
    dash: [6, 4],
    label: 'Suggestion (pending)',
    description: 'Not confirmed, not a fact',
  },
  rejected: {
    color: '#6b7a99',
    width: 1,
    dash: [2, 4],
    label: 'Rejected suggestion',
    description: 'An analyst decided against it',
  },
  co_mention: {
    color: '#3b4d7a',
    width: 1,
    dash: null,
    label: 'Mentioned together',
    description: 'In the same evidence item',
  },
}

/** The graph library puts tooltip text into HTML, so anything from the evidence must be escaped. */
export function escapeHtml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}