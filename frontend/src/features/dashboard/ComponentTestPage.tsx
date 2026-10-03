import { useState } from 'react'
import Button from '../../components/ui/Button'
import Dialog from '../../components/ui/Dialog'
import { useToast } from '../../components/ui/Toast'

// Temporary page for checking shared components. Delete it before the final release.
export default function ComponentTestPage() {
  const { notify } = useToast()
  const [open, setOpen] = useState(false)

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