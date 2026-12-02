import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { request } from '../api/client.js'
import FormField from './FormField.jsx'
import BrandWordmark from './BrandWordmark.jsx'

export default function PasswordRecovery({ reset, onReset }) {
  const navigate = useNavigate()
  const [token] = useState(() => new URLSearchParams(window.location.hash.slice(1)).get('token'))
  const [pending, setPending] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const invalidLink = reset && !token

  async function submit(event) {
    event.preventDefault()
    if (pending) return
    const fields = new FormData(event.currentTarget)
    const password = fields.get('password')
    if (reset && password !== fields.get('confirm')) {
      setError('The passwords must match.')
      return
    }
    setPending(true)
    setError('')
    try {
      const result = await request(reset ? '/auth/reset-password' : '/auth/forgot-password', {
        method: 'POST', body: reset ? { token, password } : { email: fields.get('email').trim() },
      })
      setMessage(result.message)
      if (reset) {
        onReset()
        navigate('/login', { replace: true, state: { passwordReset: true } })
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setPending(false)
    }
  }

  return <main className="auth-page"><section className="auth-card">
    <BrandWordmark className="auth-brand" />
    <h1>{reset ? 'Choose a new password' : 'Forgot password?'}</h1>
    {invalidLink && <p role="alert">This link is missing its reset token.</p>}
    {!message && !invalidLink && <form className="auth-form" onSubmit={submit}>
      {reset ? <>
        <FormField label="New password" hint="Use at least 12 characters." name="password" type="password" autoComplete="new-password" minLength={12} maxLength={1024} required />
        <FormField label="Confirm new password" name="confirm" type="password" autoComplete="new-password" required />
      </> : <FormField label="Account email" name="email" type="email" autoComplete="email" required />}
      <button className="auth-button" disabled={pending}>{reset ? 'Update password' : 'Email reset link'}</button>
    </form>}
    {message && <p role="status">{message}</p>}
    {error && <p className="auth-error" role="alert">{error}</p>}
    {reset && <p><Link to="/forgot-password">Request a new link</Link></p>}
    <p className="auth-footer"><Link to="/login">Back to sign in</Link></p>
  </section></main>
}
