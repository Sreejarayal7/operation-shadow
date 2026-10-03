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
import { Card, StatCard } from '../../components/ui/Card'
import { EmptyState } from '../../components/ui/Feedback'

// Placeholder values: real counts will come from the backend API in later phases.
const stats = [
  { label: 'Active cases', icon: FolderOpen },
  { label: 'Evidence records', icon: FileText },
  { label: 'Extracted entities', icon: Users },
  { label: 'Pending candidate links', icon: Hourglass },
  { label: 'Accepted links', icon: CheckCircle2 },
  { label: 'Rejected links', icon: XCircle },
]

export default function DashboardPage() {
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

      <section
        aria-label="Summary statistics"
        className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3"
      >
        {stats.map(({ label, icon }) => (
          <StatCard key={label} label={label} value="—" icon={icon} hint="No data yet" />
        ))}
      </section>

      <Card>
        <h2 className="text-base font-semibold">Recent case activity</h2>
        <div className="mt-4">
          <EmptyState
            icon={Activity}
            title="No activity yet"
            description="Create a case and add evidence. Activity will appear here."
          />
        </div>
      </Card>
    </motion.div>
  )
}