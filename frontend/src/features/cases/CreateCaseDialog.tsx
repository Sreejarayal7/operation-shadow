import { useState } from 'react'
import type { FormEvent } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import Button from '../../components/ui/Button'
import Dialog from '../../components/ui/Dialog'
import Input from '../../components/ui/Input'
import { useToast } from '../../components/ui/Toast'
import { errorMessage } from '../../lib/api'
import { createCase } from '../../lib/cases'

interface CreateCaseDialogProps {
  open: boolean
  onClose: () => void
}

export default function CreateCaseDialog({ open, onClose }: CreateCaseDialogProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [titleError, setTitleError] = useState<string | undefined>()

  function handleClose() {
    setTitle('')
    setDescription('')
    setTitleError(undefined)
    onClose()
  }

  const mutation = useMutation({
    mutationFn: createCase,
    onSuccess: (created) => {
      // Refresh every cached list of cases so the new one appears.
      void queryClient.invalidateQueries({ queryKey: ['cases'] })
      notify('success', `Case ${created.case_code} created.`)
      handleClose()
    },
    onError: (error) => {
      notify('error', errorMessage(error, 'Could not create the case.'))
    },
  })

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    const trimmedTitle = title.trim()
    if (trimmedTitle.length < 3) {
      setTitleError('Title must be at least 3 characters.')
      return
    }
    setTitleError(undefined)
    mutation.mutate({
      title: trimmedTitle,
      description: description.trim() || undefined,
    })
  }

  return (
    <Dialog
      open={open}
      onClose={handleClose}
      title="Create case"
      description="Use fictional or properly anonymised information only."
      footer={
        <>
          <Button variant="ghost" type="button" onClick={handleClose}>
            Cancel
          </Button>
          <Button type="submit" form="create-case-form" loading={mutation.isPending}>
            Create case
          </Button>
        </>
      }
    >
      <form id="create-case-form" onSubmit={handleSubmit} noValidate className="space-y-4">
        <Input
          label="Title"
          value={title}
          maxLength={300}
          onChange={(event) => setTitle(event.target.value)}
          error={titleError}
        />
        <div className="space-y-1.5">
          <label htmlFor="case-description" className="block text-sm font-medium text-fg">
            Description <span className="text-fg-muted">(optional)</span>
          </label>
          <textarea
            id="case-description"
            rows={4}
            maxLength={5000}
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            className="w-full rounded-lg border border-line bg-ink-900 px-3 py-2 text-sm text-fg transition focus:outline-2 focus:outline-offset-0 focus:outline-cyan-accent"
          />
        </div>
      </form>
    </Dialog>
  )
}