import { useState } from 'react'
import Button from '../../components/ui/Button'
import DataTable from '../../components/ui/DataTable'
import type { Column } from '../../components/ui/DataTable'
import Dialog from '../../components/ui/Dialog'
import { useToast } from '../../components/ui/Toast'

// Temporary page for checking shared components. Delete it before the final release.

interface DemoRow {
  id: string
  code: string
  title: string
  status: string
}

// Fictional demo rows. They exist only to preview the table layout.
const demoRows: DemoRow[] = [
  { id: '1', code: 'CASE-DEMO-001', title: 'Harbour warehouse incident', status: 'Active' },
  { id: '2', code: 'CASE-DEMO-002', title: 'Market street vehicle sightings', status: 'Active' },
  { id: '3', code: 'CASE-DEMO-003', title: 'Riverside witness statements', status: 'Archived' },
]

const columns: Column<DemoRow>[] = [
  { header: 'Case code', render: (row) => <span className="font-mono">{row.code}</span> },
  { header: 'Title', render: (row) => row.title },
  { header: 'Status', render: (row) => row.status },
]

type TableView = 'loaded' | 'loading' | 'empty'

export default function ComponentTestPage() {
  const { notify } = useToast()
  const [open, setOpen] = useState(false)
  const [view, setView] = useState<TableView>('loaded')

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Component test</h1>

      <div className="flex flex-wrap gap-3">
        <Button onClick={() => notify('success', 'Case created successfully.')}>
          Success toast
        </Button>
        <Button variant="secondary" onClick={() => notify('error', 'Could not save changes.')}>
          Error toast
        </Button>
        <Button variant="ghost" onClick={() => notify('info', 'Evidence is being processed.')}>
          Info toast
        </Button>
        <Button variant="secondary" onClick={() => setOpen(true)}>
          Open dialog
        </Button>
      </div>

      <section className="space-y-3">
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" onClick={() => setView('loaded')}>
            Table: loaded
          </Button>
          <Button variant="secondary" onClick={() => setView('loading')}>
            Table: loading
          </Button>
          <Button variant="secondary" onClick={() => setView('empty')}>
            Table: empty
          </Button>
        </div>
        <DataTable
          caption="Demo cases"
          columns={columns}
          rows={view === 'empty' ? [] : demoRows}
          rowKey={(row) => row.id}
          loading={view === 'loading'}
          emptyTitle="No cases yet"
          emptyDescription="Create your first case to get started."
        />
      </section>

      <Dialog
        open={open}
        onClose={() => setOpen(false)}
        title="Confirm action"
        description="This is a test of the dialog component."
        footer={
          <>
            <Button variant="ghost" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button
              onClick={() => {
                setOpen(false)
                notify('success', 'Confirmed.')
              }}
            >
              Confirm
            </Button>
          </>
        }
      >
        <p className="text-sm text-fg-muted">
          Press Esc, click outside, or use the buttons to close.
        </p>
      </Dialog>
    </div>
  )
}