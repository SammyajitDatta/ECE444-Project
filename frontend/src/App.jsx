import { Routes, Route, Navigate, useLocation } from 'react-router'
import { ApplicationBoard, ApplicationDetail } from './pages/Jobs/Applications.jsx'
import InterviewsPage from './pages/Jobs/Interviews.jsx'
import TrackingPage from './pages/Tracking/TrackingPage.jsx'
import PasswordRecovery from './components/PasswordRecovery.jsx'
import Navbar from './components/Navbar.jsx'
import ProfilePage from './pages/Profile/ProfilePage.jsx'
import { lazy, Suspense, useCallback, useEffect, useState } from 'react'
import { restoreSession } from './api/auth.js'
import HomePage from './pages/Home/HomePage.jsx'
import RegisterPage from './pages/Register/RegisterPage.jsx'
import SignInPage from './pages/SignIn/SignInPage.jsx'
import './App.css'

const ResumePage = lazy(() => import('./pages/Resume/ResumePage.jsx'))

function App() {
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

  if (location.pathname === '/reset-password' || location.pathname === '/forgot-password') {
    return <PasswordRecovery key={location.pathname} reset={location.pathname === '/reset-password'} onReset={endSession} />
  }

  if (!session) return (
    <Routes>
      <Route path="/login" element={<SignInPage onAuthenticated={setSession} />} />
      <Route path="/register" element={<RegisterPage onAuthenticated={setSession} />} />
      <Route path="*" element={<Navigate to="/login" replace state={{ from: location.pathname + location.search + location.hash }} />} />
    </Routes>
  )

  function updateUser(profile) {
    setSession(current => current && ({ ...current, user: { ...current.user,
      first_name: profile.first_name, last_name: profile.last_name, email: profile.email } }))
  }

  return <>
    <Navbar onSignedOut={endSession} />
    <Routes>
      <Route path="/" element={<HomePage key={location.key} token={session.access_token} />} />
      <Route path="/resumes/:resumeId?" element={<Suspense fallback={<p>Opening resumes…</p>}><ResumePage token={session.access_token} /></Suspense>} />
      <Route path="/documents" element={<TrackingPage key="documents" token={session.access_token} />} />
      <Route path="/applications" element={<ApplicationBoard token={session.access_token} />} />
      <Route path="/interviews" element={<InterviewsPage token={session.access_token} />} />
      <Route path="/applications/:id/:tab?" element={<ApplicationDetail token={session.access_token} />} />
      <Route path="/applications/new" element={<TrackingPage key="application" application token={session.access_token} />} />
      <Route path="/profile/:section?" element={<ProfilePage token={session.access_token} onUserChange={updateUser} onExpired={endSession} />} />
      <Route path="*" element={<Navigate to={(location.state?.from?.startsWith('/profile') || location.state?.from?.startsWith('/applications') || location.state?.from?.startsWith('/resumes') || location.state?.from?.startsWith('/interviews') || location.state?.from === '/documents') ? location.state.from : '/'} replace />} />
    </Routes>
  </>
}

export default App


