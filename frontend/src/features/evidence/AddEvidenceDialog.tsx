import { useState } from 'react'
import type { FormEvent } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import Button from '../../components/ui/Button'
import Dialog from '../../components/ui/Dialog'
import Input from '../../components/ui/Input'
import { useToast } from '../../components/ui/Toast'
import { errorMessage } from '../../lib/api'
import { EVIDENCE_TYPE_LABELS, createEvidence, uploadEvidence } from '../../lib/evidence'
import type { EvidenceCreateBody, EvidenceType } from '../../lib/evidence'

const MAX_UPLOAD_BYTES = 5 * 1024 * 1024
const ALLOWED_EXTENSIONS = ['.txt', '.pdf', '.docx']
const FIELD_CLASS =
  'w-full rounded-lg border border-line bg-ink-900 px-3 py-2 text-sm text-fg focus:outline-2 focus:outline-cyan-accent'

type TextType = 'incident_report' | 'witness_statement'
type Errors = Partial<Record<'title' | 'text' | 'plate' | 'location' | 'file', string>>

interface AddEvidenceDialogProps {
  caseId: string
  open: boolean
  onClose: () => void
}

export default function AddEvidenceDialog({ caseId, open, onClose }: AddEvidenceDialogProps) {
  const queryClient = useQueryClient()
  const { notify } = useToast()

  const [type, setType] = useState<EvidenceType>('witness_statement')
  const [mode, setMode] = useState<'text' | 'file'>('text')
  const [title, setTitle] = useState('')
  const [text, setText] = useState('')
  const [plate, setPlate] = useState('')
  const [vehicleDescription, setVehicleDescription] = useState('')
  const [location, setLocation] = useState('')
  const [timeValue, setTimeValue] = useState('')
  const [certainty, setCertainty] = useState<'approximate' | 'exact'>('approximate')
  const [file, setFile] = useState<File | null>(null)
  const [errors, setErrors] = useState<Errors>({})

  const isTextType = type === 'incident_report' || type === 'witness_statement'
  const isVehicle = type === 'vehicle_sighting'
  const isLocation = type === 'location_sighting'
  const usingFile = isTextType && mode === 'file'

  function resetAndClose() {
    setType('witness_statement')
    setMode('text')
    setTitle('')
    setText('')
    setPlate('')
    setVehicleDescription('')
    setLocation('')
    setTimeValue('')
    setCertainty('approximate')
    setFile(null)
    setErrors({})
    onClose()
  }

  const mutation = useMutation({
    mutationFn: async () => {
      if (usingFile && file) {
        return uploadEvidence(caseId, type as TextType, file, title.trim() || undefined)
      }
      const body: EvidenceCreateBody = { evidence_type: type, title: title.trim() }
      if (text.trim()) body.raw_text = text.trim()
      if (location.trim()) body.location_text = location.trim()
      if (isVehicle) {
        if (plate.trim()) body.vehicle_plate = plate.trim()
        if (vehicleDescription.trim()) body.vehicle_description = vehicleDescription.trim()
      }
      if (timeValue) {
        body.event_time = new Date(timeValue).toISOString()
        body.time_certainty = certainty
      }
      return createEvidence(caseId, body)
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['evidence', caseId] })
      notify('success', 'Evidence added. It is queued for processing.')
      resetAndClose()
    },
    onError: (error) => notify('error', errorMessage(error, 'Could not add the evidence.')),
  })

  function validate(): Errors {
    const found: Errors = {}
    const trimmedTitle = title.trim()
    if (usingFile) {
      if (trimmedTitle && trimmedTitle.length < 3) found.title = 'Title must be at least 3 characters.'
      if (!file) {
        found.file = 'Choose a file.'
      } else {
        const lowerName = file.name.toLowerCase()
        if (!ALLOWED_EXTENSIONS.some((ext) => lowerName.endsWith(ext))) {
          found.file = 'Only .txt, .pdf and .docx files are supported.'
        } else if (file.size > MAX_UPLOAD_BYTES) {
          found.file = 'The file is larger than 5 MB.'
        }
      }
      return found
    }
    if (trimmedTitle.length < 3) found.title = 'Title must be at least 3 characters.'
    if (isTextType && text.trim().length < 10) found.text = 'Enter at least 10 characters of text.'
    if (isVehicle && !plate.trim() && !vehicleDescription.trim()) {
      found.plate = 'Enter a plate or a vehicle description.'
    }
    if (isLocation && !location.trim()) found.location = 'A location is required.'
    return found
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    const found = validate()
    setErrors(found)
    if (Object.keys(found).length === 0) mutation.mutate()
  }

  return (
    <Dialog
      open={open}
      onClose={resetAndClose}
      title="Add evidence"
      description="Use fictional or properly anonymised information only."
      footer={
        <>
          <Button variant="ghost" type="button" onClick={resetAndClose}>
            Cancel
          </Button>
          <Button type="submit" form="add-evidence-form" loading={mutation.isPending}>
            Add evidence
          </Button>
        </>
      }
    >
      <form
        id="add-evidence-form"
        onSubmit={handleSubmit}
        noValidate
        className="max-h-[60vh] space-y-4 overflow-y-auto pr-1"
      >
        <div className="space-y-1.5">
          <label htmlFor="evidence-type" className="block text-sm font-medium text-fg">
            Type
          </label>
          <select
            id="evidence-type"
            value={type}
            onChange={(event) => {
              setType(event.target.value as EvidenceType)
              setMode('text')
              setErrors({})
            }}
            className={FIELD_CLASS}
          >
            {(Object.keys(EVIDENCE_TYPE_LABELS) as EvidenceType[]).map((key) => (
              <option key={key} value={key}>
                {EVIDENCE_TYPE_LABELS[key]}
              </option>
            ))}
          </select>
        </div>

        {isTextType && (
          <div className="space-y-1.5">
            <label htmlFor="evidence-mode" className="block text-sm font-medium text-fg">
              Source
            </label>
            <select
              id="evidence-mode"
              value={mode}
              onChange={(event) => {
                setMode(event.target.value as 'text' | 'file')
                setErrors({})
              }}
              className={FIELD_CLASS}
            >
              <option value="text">Type the text</option>
              <option value="file">Upload a file (.txt, .pdf, .docx)</option>
            </select>
          </div>
        )}

        <Input
          label={usingFile ? 'Title (optional, defaults to the file name)' : 'Title'}
          value={title}
          maxLength={300}
          onChange={(event) => setTitle(event.target.value)}
          error={errors.title}
        />

        {usingFile ? (
          <div className="space-y-1.5">
            <label htmlFor="evidence-file" className="block text-sm font-medium text-fg">
              File (up to 5 MB)
            </label>
            <input
              id="evidence-file"
              type="file"
              accept=".txt,.pdf,.docx"
              onChange={(event) => setFile(event.target.files?.[0] ?? null)}
              aria-invalid={errors.file ? true : undefined}
              className="block w-full text-sm text-fg-muted file:mr-3 file:rounded-lg file:border-0 file:bg-ink-700 file:px-3 file:py-2 file:text-sm file:text-fg"
            />
            {errors.file && (
              <p role="alert" className="text-xs text-bad">
                {errors.file}
              </p>
            )}
            <p className="text-xs text-fg-muted">
              Scanned documents without selectable text are not supported.
            </p>
          </div>
        ) : (
          <>
            {isVehicle && (
              <>
                <Input
                  label="Vehicle plate"
                  value={plate}
                  maxLength={20}
                  onChange={(event) => setPlate(event.target.value)}
                  error={errors.plate}
                />
                <Input
                  label="Vehicle description"
                  value={vehicleDescription}
                  maxLength={200}
                  onChange={(event) => setVehicleDescription(event.target.value)}
                />
              </>
            )}

            <Input
              label={isLocation ? 'Location' : 'Location (optional)'}
              value={location}
              maxLength={300}
              onChange={(event) => setLocation(event.target.value)}
              error={errors.location}
            />

            <div className="space-y-1.5">
              <label htmlFor="evidence-text" className="block text-sm font-medium text-fg">
                {isTextType ? 'Text' : 'Notes (optional)'}
              </label>
              <textarea
                id="evidence-text"
                rows={isTextType ? 6 : 3}
                maxLength={50000}
                value={text}
                onChange={(event) => setText(event.target.value)}
                aria-invalid={errors.text ? true : undefined}
                className={FIELD_CLASS}
              />
              {errors.text && (
                <p role="alert" className="text-xs text-bad">
                  {errors.text}
                </p>
              )}
            </div>

            <Input
              label="When it happened (optional)"
              type="datetime-local"
              value={timeValue}
              onChange={(event) => setTimeValue(event.target.value)}
            />
            {timeValue && (
              <div className="space-y-1.5">
                <label htmlFor="time-certainty" className="block text-sm font-medium text-fg">
                  How sure is this time?
                </label>
                <select
                  id="time-certainty"
                  value={certainty}
                  onChange={(event) => setCertainty(event.target.value as 'approximate' | 'exact')}
                  className={FIELD_CLASS}
                >
                  <option value="approximate">Approximate</option>
                  <option value="exact">Exact</option>
                </select>
              </div>
            )}
          </>
        )}
      </form>
    </Dialog>
  )
}