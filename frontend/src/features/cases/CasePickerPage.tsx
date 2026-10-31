import { useQuery } from '@tanstack/react-query'
import { FolderOpen } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Card } from '../../components/ui/Card'
import { EmptyState, Skeleton } from '../../components/ui/Feedback'
import { errorMessage } from '../../lib/api'
import { fetchCases } from '../../lib/cases'
import { StatusBadge } from './CasesPage'

interface CasePickerPageProps {
  section: string
  title: string
}

export default function CasePickerPage({ section, title }: CasePickerPageProps) {
  const query = useQuery({
    queryKey: ['cases', 'picker'],
    queryFn: () => fetchCases({ limit: 100 }),
  })
  const cases = query.data?.items ?? []

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">{title}</h1>
        <p className="mt-1 text-sm text-fg-muted">
          {title} belongs to a case. Choose a case to open it.
        </p>
      </div>

      {query.isPending && (
        <div className="space-y-3" aria-busy="true">
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
        </div>
      )}

      {query.isError && (
        <Card role="alert">
          <p className="text-sm text-bad">{errorMessage(query.error, 'Could not load your cases.')}</p>
        </Card>
      )}

      {query.isSuccess && cases.length === 0 && (
        <EmptyState
          icon={FolderOpen}
          title="No cases yet"
          description="Create a case first, then you can open its pages from here."
          action={
            <Link to="/cases" className="text-sm font-medium text-cyan-accent hover:underline">
              Go to cases
            </Link>
          }
        />
      )}

      {cases.length > 0 && (
        <ul className="space-y-3">
          {cases.map((item) => (
            <li key={item.id}>
              <Link
                to={`/cases/${item.id}/${section}`}
                className="block rounded-2xl border border-line bg-ink-800/70 p-4 hover:bg-ink-700/60"
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <p className="font-medium text-fg">{item.title}</p>
                    <p className="mt-0.5 text-xs text-fg-muted">
                      <span className="font-mono">{item.case_code}</span> - your role: {item.my_role}
                    </p>
                  </div>
                  <StatusBadge status={item.status} />
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}