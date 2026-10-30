import { useQuery } from '@tanstack/react-query'
import { motion } from 'framer-motion'
import {
  Activity,
  CheckCircle2,
  FileText,
  FolderOpen,
  Hourglass,
  Users,
  XCircle,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Card, StatCard } from '../../components/ui/Card'
import { EmptyState, Skeleton } from '../../components/ui/Feedback'
import { errorMessage } from '../../lib/api'
import { fetchDashboardStats } from '../../lib/dashboard'
import type { DashboardStats } from '../../lib/dashboard'
import { formatDateTime } from '../../lib/format'

interface ActivityItem {
  key: string
  when: string
  text: string
  to: string
}

function buildActivity(data: DashboardStats): ActivityItem[] {
  const items: ActivityItem[] = [
    ...data.recent_evidence.map((e) => ({
      key: `e-${e.id}`,
      when: e.created_at,
      text: `${e.case_code}: evidence added - ${e.title} (${e.status})`,
      to: `/cases/${e.case_id}/evidence/${e.id}`,
    })),
    ...data.recent_decisions.map((d) => ({
      key: `d-${d.link_id}`,
      when: d.decided_at,
      text: `${d.case_code}: a candidate link was ${d.status} by a reviewer`,
      to: `/cases/${d.case_id}/review`,
    })),
  ]
  return items.sort((a, b) => b.when.localeCompare(a.when)).slice(0, 8)
}

function toChartData(counts: Record<string, number>) {
  return Object.entries(counts).map(([name, value]) => ({ name, value }))
}

function CountChart({ title, counts, color }: { title: string; counts: Record<string, number>; color: string }) {
  return (
    <Card>
      <h2 className="text-base font-semibold">{title}</h2>
      <div className="mt-4 h-56">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={toChartData(counts)}>
            <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
            <XAxis dataKey="name" stroke="#94a3b8" fontSize={12} />
            <YAxis allowDecimals={false} stroke="#94a3b8" fontSize={12} />
            <Tooltip
              contentStyle={{ background: '#0f172a', border: '1px solid #334155', borderRadius: 8 }}
            />
            <Bar dataKey="value" fill={color} radius={[4, 4, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </Card>
  )
}

export default function DashboardPage() {
  const query = useQuery({ queryKey: ['dashboard-stats'], queryFn: fetchDashboardStats })
  const data = query.data

  const inProgress = data ? data.evidence_by_status.queued + data.evidence_by_status.processing : 0
  const stats = [
    {
      label: 'Active cases',
      icon: FolderOpen,
      value: data?.active_cases,
      hint: data ? `${data.archived_cases} archived` : '',
    },
    {
      label: 'Evidence records',
      icon: FileText,
      value: data?.evidence_total,
      hint: data
        ? `${data.evidence_by_status.processed} processed, ${inProgress} in progress, ${data.evidence_by_status.failed} failed`
        : '',
    },
    { label: 'Extracted entities', icon: Users, value: data?.entities_total, hint: 'Across your cases' },
    {
      label: 'Pending candidate links',
      icon: Hourglass,
      value: data?.links_by_status.pending,
      hint: 'Waiting for human review',
    },
    {
      label: 'Accepted links',
      icon: CheckCircle2,
      value: data?.links_by_status.accepted,
      hint: 'Confirmed by a reviewer',
    },
    {
      label: 'Rejected links',
      icon: XCircle,
      value: data?.links_by_status.rejected,
      hint: 'Rejected by a reviewer',
    },
  ]
  const activity = data ? buildActivity(data) : []

  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, ease: 'easeOut' }}
      className="space-y-6"
    >
      <div>
        <h1 className="text-2xl font-semibold">Dashboard</h1>
        <p className="mt-1 text-sm text-fg-muted">
          Overview of your cases, evidence and review queue.
        </p>
      </div>

      {query.isError && (
        <Card>
          <p role="alert" className="text-sm text-red-400">
            {errorMessage(query.error, 'Could not load the dashboard.')}
          </p>
        </Card>
      )}

      <section
        aria-label="Summary statistics"
        className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3"
      >
        {stats.map(({ label, icon, value, hint }) =>
          query.isLoading ? (
            <Skeleton key={label} className="h-32" />
          ) : (
            <StatCard key={label} label={label} value={value ?? 0} icon={icon} hint={hint} />
          ),
        )}
      </section>

      {data && (
        <section aria-label="Charts" className="grid gap-4 lg:grid-cols-2">
          <CountChart title="Candidate links by status" counts={data.links_by_status} color="#6366f1" />
          <CountChart title="Entities by type" counts={data.entities_by_type} color="#22d3ee" />
        </section>
      )}

      <Card>
        <h2 className="text-base font-semibold">Recent case activity</h2>
        <div className="mt-4">
          {query.isLoading ? (
            <Skeleton className="h-24" />
          ) : activity.length === 0 ? (
            <EmptyState
              icon={Activity}
              title="No activity yet"
              description="Create a case and add evidence. Activity will appear here."
            />
          ) : (
            <ul className="divide-y divide-line">
              {activity.map((item) => (
                <li key={item.key} className="py-3">
                  <Link to={item.to} className="text-sm text-fg hover:text-cyan-accent">
                    {item.text}
                  </Link>
                  <p className="mt-0.5 text-xs text-fg-muted">{formatDateTime(item.when)}</p>
                </li>
              ))}
            </ul>
          )}
        </div>
      </Card>
    </motion.div>
  )
}