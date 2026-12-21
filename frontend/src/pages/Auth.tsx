import { lazy, Suspense, useState, type ReactNode } from 'react'
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { motion } from 'framer-motion'
import { Activity, BrainCircuit, Database, Eye, EyeOff, ShieldAlert } from 'lucide-react'
import { Logo } from '../components/brand/Logo'
import { api, errorMessage } from '../lib/api'
import { useAuth } from '../lib/auth'
import { Button, Field, Input, TypeText } from '../components/ui'

const Globe = lazy(() => import('../components/globe/Globe'))
const rise = { hidden: { opacity: 0, y: 14 }, show: { opacity: 1, y: 0, transition: { duration: 0.6, ease: [0.16, 1, 0.3, 1] as const } } }

export const passwordSchema = z.string()
  .min(10, 'At least 10 characters')
  .regex(/[a-z]/, 'Add a lower-case letter')
  .regex(/[A-Z]/, 'Add an upper-case letter')
  .regex(/\d/, 'Add a digit')
  .regex(/[^A-Za-z0-9]/, 'Add a symbol')

const FEATURES = [
  { icon: Activity, title: 'Real-time monitoring', text: 'Kafka sensor streams with instant alerts' },
  { icon: Database, title: 'Big data analytics', text: 'HDFS storage and Hadoop MapReduce on YARN' },
  { icon: BrainCircuit, title: 'Predictive insights', text: 'Forecasts with intervals, checked against baselines' },
  { icon: ShieldAlert, title: 'Climate alerts', text: 'Rules, anomaly detection and notifications' },
]

function Shell({ title, subtitle, children }: { title: string; subtitle: string; children: ReactNode }) {
  return (
    <div className="grid min-h-full lg:grid-cols-[1.15fr_1fr]">
      <div className="relative hidden overflow-hidden border-r border-line lg:flex lg:flex-col lg:justify-between lg:p-10 xl:p-12"
        style={{ background: 'radial-gradient(60rem 40rem at 70% 40%, rgba(63,169,224,.14), transparent 60%), var(--es-bg-2)' }}>
        <div className="relative z-10"><Logo subtitle="Climate Intelligence Platform" /></div>
        <div className="relative z-10 grid items-center gap-6 xl:grid-cols-[1fr_minmax(0,330px)]">
          <motion.div initial="hidden" animate="show" variants={{ show: { transition: { staggerChildren: 0.08 } } }}>
            <motion.h1 variants={rise} className="text-4xl font-semibold leading-[1.1] tracking-tight xl:text-[2.5rem] 2xl:text-5xl"><TypeText text="Understanding Climate." speed={45} caret={false} /><br /><span className="text-gradient"><TypeText text="Predicting Tomorrow." speed={45} delay={1100} /></span></motion.h1>
            <motion.p variants={rise} className="mt-4 max-w-md text-sm leading-relaxed text-fg-2">Monitor · Analyze · Predict · Take action. Ingest weather-station, satellite and sensor data, process it at scale on Hadoop, and turn it into trends, forecasts and alerts.</motion.p>
            <ul className="mt-7 space-y-3">
              {FEATURES.map((f) => (
                <motion.li key={f.title} variants={rise} className="group flex items-center gap-3">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-primary/30 bg-primary/10 text-primary-2 transition group-hover:scale-110 group-hover:shadow-[var(--es-glow)]"><f.icon className="h-4 w-4" /></span>
                  <span><span className="block text-sm font-medium">{f.title}</span><span className="block text-xs text-fg-2">{f.text}</span></span>
                </motion.li>
              ))}
            </ul>
          </motion.div>
          <motion.div className="float-slow mx-auto hidden w-full max-w-[330px] xl:block" initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 1, ease: [0.16, 1, 0.3, 1] }}>
            <Suspense fallback={<div className="aspect-square w-full rounded-full bg-surface-2/50" />}>
              <Globe showControls={false} label="Rotating globe" />
            </Suspense>
          </motion.div>
        </div>
        <p className="relative z-10 text-xs text-fg-2">Data: NOAA NCEI GHCN-Daily · Our World in Data</p>
      </div>
      <div className="flex items-center justify-center p-6">
        <motion.div initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, ease: [0.16, 1, 0.3, 1] }} className="card w-full max-w-sm p-7">
          <div className="mb-5 lg:hidden"><Logo /></div>
          <h2 className="text-2xl font-semibold tracking-tight">{title}</h2>
          <p className="mb-6 mt-1 text-sm text-fg-2">{subtitle}</p>
          {children}
        </motion.div>
      </div>
    </div>
  )
}

function PasswordInput({ invalid, ...rest }: React.InputHTMLAttributes<HTMLInputElement> & { invalid?: boolean }) {
  const [show, setShow] = useState(false)
  return (
    <div className="relative">
      <Input type={show ? 'text' : 'password'} invalid={invalid} {...rest} />
      <button type="button" onClick={() => setShow((s) => !s)} aria-label={show ? 'Hide password' : 'Show password'} className="absolute right-2.5 top-1/2 -translate-y-1/2 text-fg-2">
        {show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
      </button>
    </div>
  )
}

const loginSchema = z.object({ email: z.string().email('Enter a valid email'), password: z.string().min(1, 'Password is required'), remember: z.boolean() })

export function LoginPage() {
  const { user, login } = useAuth()
  const nav = useNavigate()
  const loc = useLocation() as { state?: { from?: string } }
  const [error, setError] = useState('')
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm({ resolver: zodResolver(loginSchema), defaultValues: { email: '', password: '', remember: true } })
  if (user) return <Navigate to={loc.state?.from || '/'} replace />
  const onSubmit = handleSubmit(async (v) => {
    setError('')
    try { await login(v.email, v.password, v.remember); nav(loc.state?.from || '/', { replace: true }) } catch (e) { setError(errorMessage(e)) }
  })
  return (
    <Shell title="Sign in" subtitle="Access the EarthScape climate intelligence platform.">
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        {error && <p role="alert" className="rounded-lg border border-critical/40 bg-critical/10 px-3 py-2 text-sm text-critical">{error}</p>}
        <Field label="Email" htmlFor="email" error={errors.email?.message}><Input id="email" type="email" autoComplete="username" invalid={!!errors.email} {...register('email')} /></Field>
        <Field label="Password" htmlFor="password" error={errors.password?.message}><PasswordInput id="password" autoComplete="current-password" invalid={!!errors.password} {...register('password')} /></Field>
        <div className="flex items-center justify-between text-sm">
          <label className="flex items-center gap-2 text-fg-2"><input type="checkbox" {...register('remember')} />Keep me signed in</label>
          <Link to="/forgot-password" className="text-primary-2 hover:underline">Forgot password?</Link>
        </div>
        <Button type="submit" className="w-full" loading={isSubmitting}>Sign in</Button>
        <p className="text-center text-sm text-fg-2">No account? <Link to="/register" className="text-primary-2 hover:underline">Register as an analyst</Link></p>
      </form>
    </Shell>
  )
}

const registerSchema = z.object({
  full_name: z.string().min(2, 'Enter your full name').max(100),
  email: z.string().email('Enter a valid email'),
  organization: z.string().max(120).optional(),
  password: passwordSchema,
  confirm: z.string(),
  accept_privacy: z.boolean().refine((v) => v, 'You must accept the privacy notice'),
}).refine((v) => v.password === v.confirm, { path: ['confirm'], message: 'Passwords do not match' })

export function RegisterPage() {
  const { user, register: doRegister } = useAuth()
  const nav = useNavigate()
  const [error, setError] = useState('')
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm({ resolver: zodResolver(registerSchema), defaultValues: { accept_privacy: false } })
  if (user) return <Navigate to="/" replace />
  const onSubmit = handleSubmit(async (v) => {
    setError('')
    try { await doRegister({ email: v.email, full_name: v.full_name, password: v.password, organization: v.organization || undefined, accept_privacy: v.accept_privacy }); nav('/') } catch (e) { setError(errorMessage(e)) }
  })
  return (
    <Shell title="Create an analyst account" subtitle="New accounts receive the Analyst role. Administrators can grant more access.">
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        {error && <p role="alert" className="rounded-lg border border-critical/40 bg-critical/10 px-3 py-2 text-sm text-critical">{error}</p>}
        <Field label="Full name" htmlFor="full_name" required error={errors.full_name?.message}><Input id="full_name" autoComplete="name" invalid={!!errors.full_name} {...register('full_name')} /></Field>
        <Field label="Email" htmlFor="remail" required error={errors.email?.message}><Input id="remail" type="email" autoComplete="email" invalid={!!errors.email} {...register('email')} /></Field>
        <Field label="Organization" htmlFor="org" error={errors.organization?.message}><Input id="org" {...register('organization')} /></Field>
        <Field label="Password" htmlFor="rpw" required error={errors.password?.message} hint="10+ characters with upper, lower, digit and symbol"><PasswordInput id="rpw" autoComplete="new-password" invalid={!!errors.password} {...register('password')} /></Field>
        <Field label="Confirm password" htmlFor="rpw2" required error={errors.confirm?.message}><PasswordInput id="rpw2" autoComplete="new-password" invalid={!!errors.confirm} {...register('confirm')} /></Field>
        <div>
          <label className="flex items-start gap-2 text-sm text-fg-2"><input type="checkbox" className="mt-0.5" aria-invalid={!!errors.accept_privacy} {...register('accept_privacy')} />
            <span>I have read the <Link to="/privacy" className="text-primary-2 hover:underline">privacy notice</Link> and agree to my account data being processed as described.</span></label>
          {errors.accept_privacy && <p role="alert" className="mt-1 text-xs text-critical">{String(errors.accept_privacy.message)}</p>}
        </div>
        <Button type="submit" className="w-full" loading={isSubmitting}>Create account</Button>
        <p className="text-center text-sm text-fg-2">Already registered? <Link to="/login" className="text-primary-2 hover:underline">Sign in</Link></p>
      </form>
    </Shell>
  )
}

export function ForgotPasswordPage() {
  const [sent, setSent] = useState('')
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm({ resolver: zodResolver(z.object({ email: z.string().email('Enter a valid email') })) })
  const onSubmit = handleSubmit(async (v) => { const r = await api.post<{ message: string }>('/auth/forgot-password', v); setSent(r.message) })
  return (
    <Shell title="Reset your password" subtitle="We'll email a single-use reset link valid for 30 minutes.">
      {sent ? (
        <div className="space-y-4"><p role="status" className="rounded-lg border border-success/40 bg-success/10 px-3 py-2 text-sm text-success">{sent}</p><Link to="/login" className="text-sm text-primary-2 hover:underline">Back to sign in</Link></div>
      ) : (
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <Field label="Email" htmlFor="femail" error={errors.email?.message}><Input id="femail" type="email" invalid={!!errors.email} {...register('email')} /></Field>
          <Button type="submit" className="w-full" loading={isSubmitting}>Send reset link</Button>
          <Link to="/login" className="block text-center text-sm text-primary-2 hover:underline">Back to sign in</Link>
        </form>
      )}
    </Shell>
  )
}

const resetSchema = z.object({ new_password: passwordSchema, confirm: z.string() }).refine((v) => v.new_password === v.confirm, { path: ['confirm'], message: 'Passwords do not match' })

export function ResetPasswordPage() {
  const [params] = useSearchParams()
  const token = params.get('token') || ''
  const [done, setDone] = useState(false)
  const [error, setError] = useState('')
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm({ resolver: zodResolver(resetSchema) })
  const onSubmit = handleSubmit(async (v) => {
    setError('')
    try { await api.post('/auth/reset-password', { token, new_password: v.new_password }); setDone(true) } catch (e) { setError(errorMessage(e)) }
  })
  return (
    <Shell title="Choose a new password" subtitle="All existing sessions will be signed out.">
      {!token ? <p className="text-sm text-critical">This reset link is missing its token.</p> : done ? (
        <div className="space-y-4"><p role="status" className="rounded-lg border border-success/40 bg-success/10 px-3 py-2 text-sm text-success">Password updated. You can now sign in.</p><Link to="/login" className="text-sm text-primary-2 hover:underline">Sign in</Link></div>
      ) : (
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          {error && <p role="alert" className="rounded-lg border border-critical/40 bg-critical/10 px-3 py-2 text-sm text-critical">{error}</p>}
          <Field label="New password" htmlFor="np" error={errors.new_password?.message}><PasswordInput id="np" autoComplete="new-password" invalid={!!errors.new_password} {...register('new_password')} /></Field>
          <Field label="Confirm" htmlFor="np2" error={errors.confirm?.message}><PasswordInput id="np2" autoComplete="new-password" invalid={!!errors.confirm} {...register('confirm')} /></Field>
          <Button type="submit" className="w-full" loading={isSubmitting}>Update password</Button>
        </form>
      )}
    </Shell>
  )
}
