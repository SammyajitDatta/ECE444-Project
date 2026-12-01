import { NavLink, Link } from 'react-router'
import { useState } from 'react'
import { signOut } from '../api/auth.js'
import BrandWordmark from './BrandWordmark.jsx'

export default function Navbar({ onSignedOut }) {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  async function logout() {
    setPending(true)
    try { await signOut(); onSignedOut() }
    catch (err) { setError(err.message); setPending(false) }
  }
  return <header className="app-header"><div className="header-inner">
    <Link to="/" className="wordmark"><BrandWordmark /></Link>
    <nav aria-label="Main navigation"><NavLink end to="/">Home</NavLink><NavLink to="/profile">Profile</NavLink><NavLink to="/applications">Applications</NavLink><NavLink to="/interviews">Interviews</NavLink><NavLink to="/resumes">Resumes</NavLink><NavLink to="/documents">Documents</NavLink></nav>
    <button onClick={logout} disabled={pending}>{pending ? 'Signing out…' : 'Sign out'}</button>
  </div>{error && <p role="alert" className="auth-error">{error}</p>}</header>
}


