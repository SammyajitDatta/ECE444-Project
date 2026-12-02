import { useRef, useState } from 'react'
import { signInWithGoogle } from '../api/auth.js'
import GoogleSignIn from './GoogleSignIn.jsx'
import BrandWordmark from './BrandWordmark.jsx'

export default function AuthForm({
  title,
  submitLabel,
  pendingLabel,
  onSubmit,
  onAuthenticated,
  googleButtonText,
  children,
  footer,
}) {
  const [linkCredential, setLinkCredential] = useState(null)
  const activeRequest = useRef(false)
  const [pending, setPending] = useState(null)
  const [error, setError] = useState('')

  async function authenticate(method, requestSession) {
    if (activeRequest.current) return

    activeRequest.current = true
    setError('')
    setPending(method)
    try {
      onAuthenticated(await requestSession())
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      activeRequest.current = false
      setPending(null)
    }
  }

  function handleSubmit(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    if (linkCredential) return authenticate('google', () => signInWithGoogle(linkCredential, fields.get('linkPassword')))
    return authenticate('password', () => onSubmit(fields))
  }

  function handleGoogleCredential(credential) {
    return authenticate('google', async () => {
      try {
        return await signInWithGoogle(credential)
      } catch (err) {
        if (err.status === 409) setLinkCredential(credential)
        throw err
      }
    })
  }

  return (
    <main className="auth-page">
      <section className="auth-card" aria-labelledby="auth-title">
        <BrandWordmark className="auth-brand" />
        <h1 id="auth-title">{title}</h1>
        <form className="auth-form" onSubmit={handleSubmit} aria-busy={pending === 'password'}>
          {linkCredential ? <div className="auth-field">
            <label htmlFor="linkPassword">Existing ApplyPilot password</label>
            <input id="linkPassword" name="linkPassword" type="password" autoComplete="current-password" required />
            <button type="button" disabled={Boolean(pending)} onClick={() => { setLinkCredential(null); setError('') }}>Cancel</button>
          </div> : children}
          <button className="auth-button" type="submit" disabled={Boolean(pending)}>
            {linkCredential ? 'Link Google and sign in' : pending === 'password' ? pendingLabel : submitLabel}
          </button>
        </form>
        {!linkCredential && <GoogleSignIn
          text={googleButtonText}
          onCredential={handleGoogleCredential}
          disabled={Boolean(pending)}
        />}
        {pending === 'google' && <p className="auth-feedback" role="status">Signing in with Google.</p>}
        {error && <p className="auth-error auth-feedback" role="alert">{error}</p>}
        <p className="auth-footer">{footer}</p>
      </section>
    </main>
  )
}
