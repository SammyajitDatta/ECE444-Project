import { useCallback, useEffect, useMemo, useState } from 'react'
import { Navigate, Route, Routes, useLocation, useParams } from 'react-router'
import { restoreSession } from './api/auth.js'
import { authenticatedClient } from './api/profile.js'
import Navbar from './components/Navbar.jsx'
import RegisterPage from './pages/Register/RegisterPage.jsx'
import SignInPage from './pages/SignIn/SignInPage.jsx'
import { ApplicationBoard, ApplicationDetail } from './pages/Jobs/Applications.jsx'
import './styles/workspace.css'
import './App.css'

function ExistingApplication({ api, research = false }) {
  const { id } = useParams()
  return <ApplicationDetail key={id + (research ? '/research' : '')} api={api} research={research}/>
}

export default function App() {
  const [session, setSession] = useState(undefined)
  const [startupError, setStartupError] = useState('')
  const [restoreAttempt, setRestoreAttempt] = useState(0)
  const location = useLocation()
  const endSession = useCallback(() => setSession(null), [])

  useEffect(() => {
    let active = true
    restoreSession().then(
      (restoredSession) => {
        if (!active) return
        setSession(restoredSession)
      },
      (error) => {
        if (active) setStartupError(error.message)
      },
    )
    return () => {
      active = false
    }
  }, [restoreAttempt])

  function retrySession() {
    setStartupError('')
    setRestoreAttempt((attempt) => attempt + 1)
  }

  const token = session?.access_token
  const api = useMemo(() => {
    if (!token) return null
    const send = authenticatedClient(token)
    return async (...args) => {
      try {
        return await send(...args)
      } catch (err) {
        if ([401, 403].includes(err.status) || err.invalidToken) {
          setSession(current => current?.access_token === token ? null : current)
        }
        throw err
      }
    }
  }, [token])

  if (session === undefined) {
    return (
      <main className="auth-page">
        {startupError ? (
          <div className="auth-card">
            <p className="auth-error" role="alert">{startupError}</p>
            <button className="auth-button" type="button" onClick={retrySession}>Try again</button>
          </div>
        ) : <p role="status">Loading…</p>}
      </main>
    )
  }

  if (!session) return (
    <Routes>
      <Route path="/login" element={<SignInPage onAuthenticated={setSession} />} />
      <Route path="/register" element={<RegisterPage onAuthenticated={setSession} />} />
      <Route path="*" element={<Navigate to="/login" replace state={{ from: location.pathname + location.search + location.hash }} />} />
    </Routes>
  )

  return <>
    <Navbar onSignedOut={endSession}/>
    <Routes>
      <Route path="/applications" element={<ApplicationBoard api={api}/>}/>
      <Route path="/applications/new" element={<ApplicationDetail key="new" api={api} creating/>}/>
      <Route path="/applications/:id" element={<ExistingApplication api={api}/>}/>
      <Route path="/applications/:id/research" element={<ExistingApplication api={api} research/>}/>
      <Route path="*" element={<Navigate replace to={/^\/applications(?:[/?#]|$)/.test(location.state?.from || '') ? location.state.from : '/applications'}/>}/>
    </Routes>
  </>
}
