import { useState } from 'react'
import type { FormEvent } from 'react'
import { motion } from 'framer-motion'
import { ShieldCheck } from 'lucide-react'
import Button from '../../components/ui/Button'
import Input from '../../components/ui/Input'
import { useToast } from '../../components/ui/Toast'
import { errorMessage } from '../../lib/api'
import { useAuth } from './AuthContext'

type Mode = 'login' | 'register'

interface FormErrors {
  fullName?: string
  email?: string
  password?: string
  confirm?: string
}

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

function validate(mode: Mode, values: Record<string, string>): FormErrors {
  const errors: FormErrors = {}
  if (mode === 'register' && values.fullName.trim().length < 2) {
    errors.fullName = 'Enter your full name.'
  }
  if (!EMAIL_PATTERN.test(values.email)) {
    errors.email = 'Enter a valid email address.'
  }
  if (values.password.length < 8) {
    errors.password = 'Password must be at least 8 characters.'
  }
  if (mode === 'register' && values.confirm !== values.password) {
    errors.confirm = 'Passwords do not match.'
  }
  return errors
}

export default function AuthPage() {
  const { login, register } = useAuth()
  const { notify } = useToast()
  const [mode, setMode] = useState<Mode>('login')
  const [values, setValues] = useState({ fullName: '', email: '', password: '', confirm: '' })
  const [errors, setErrors] = useState<FormErrors>({})
  const [submitting, setSubmitting] = useState(false)

  const isLogin = mode === 'login'

  function update(field: keyof typeof values, value: string) {
    setValues((prev) => ({ ...prev, [field]: value }))
  }

  function switchMode(next: Mode) {
    setMode(next)
    setErrors({})
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    const found = validate(mode, values)
    setErrors(found)
    if (Object.keys(found).length > 0) return

    setSubmitting(true)
    try {
      if (isLogin) {
        await login(values.email, values.password)
      } else {
        await register(values.email, values.fullName.trim(), values.password)
      }
      // On success the route guard moves you to the dashboard automatically.
    } catch (error) {
      notify('error', errorMessage(error, isLogin ? 'Sign in failed.' : 'Registration failed.'))
      setSubmitting(false)
    }
  }

  return (
    <main className="flex min-h-full items-center justify-center bg-ink-950 p-6">
      <motion.section
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.4, ease: 'easeOut' }}
        className="w-full max-w-md rounded-2xl border border-line bg-ink-800/70 p-8 shadow-2xl backdrop-blur"
      >
        <div className="flex items-center gap-3">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-accent/20 text-cyan-accent">
            <ShieldCheck className="h-5 w-5" aria-hidden="true" />
          </span>
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.25em] text-cyan-accent">
              Operation Shadow
            </p>
            <p className="text-xs text-fg-muted">Evidence correlation workspace</p>
          </div>
        </div>

        <h1 className="mt-6 text-2xl font-semibold">
          {isLogin ? 'Sign in' : 'Create your account'}
        </h1>
        <p className="mt-1 text-sm text-fg-muted">
          {isLogin
            ? 'Access your cases and review queue.'
            : 'Analyst access for case review.'}
        </p>

        <form onSubmit={handleSubmit} noValidate className="mt-6 space-y-4">
          {!isLogin && (
            <Input
              label="Full name"
              autoComplete="name"
              value={values.fullName}
              onChange={(e) => update('fullName', e.target.value)}
              error={errors.fullName}
            />
          )}
          <Input
            label="Email"
            type="email"
            autoComplete="email"
            value={values.email}
            onChange={(e) => update('email', e.target.value)}
            error={errors.email}
          />
          <Input
            label="Password"
            type="password"
            autoComplete={isLogin ? 'current-password' : 'new-password'}
            value={values.password}
            onChange={(e) => update('password', e.target.value)}
            error={errors.password}
          />
          {!isLogin && (
            <Input
              label="Confirm password"
              type="password"
              autoComplete="new-password"
              value={values.confirm}
              onChange={(e) => update('confirm', e.target.value)}
              error={errors.confirm}
            />
          )}

          <Button type="submit" className="w-full" loading={submitting}>
            {isLogin ? 'Sign in' : 'Create account'}
          </Button>
        </form>

        <p className="mt-6 text-center text-sm text-fg-muted">
          {isLogin ? 'No account yet?' : 'Already registered?'}{' '}
          <button
            type="button"
            onClick={() => switchMode(isLogin ? 'register' : 'login')}
            className="font-medium text-cyan-accent hover:underline"
          >
            {isLogin ? 'Create one' : 'Sign in'}
          </button>
        </p>

        <p className="mt-6 border-t border-line pt-4 text-xs text-fg-muted">
          Decision-support tool. Similarity results are suggestions for human review, not
          proof of identity or wrongdoing.
        </p>
      </motion.section>
    </main>
  )
}