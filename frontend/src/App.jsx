import { useCallback, useState } from 'react'
import { Link, Navigate, Route, Routes, useParams } from 'react-router'
import { request } from './api/client.js'
import BrandWordmark from './components/BrandWordmark.jsx'
import { ApplicationBoard, ApplicationDetail } from './pages/Jobs/Applications.jsx'
import './styles/workspace.css'
import './App.css'

function ExistingApplication({ api, research = false }) {
  const { id } = useParams()
  return <ApplicationDetail key={id + (research ? '/research' : '')} api={api} research={research}/>
}

export default function App() {
  const [token, setToken] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const api = useCallback(async (path, method = 'GET', body, blob = false) => {
    try {
      return await request(path, { method, body, blob, headers: { Authorization: 'Bearer ' + token } })
    } catch (err) {
      if ([401, 403].includes(err.status) || err.invalidToken) {
        setToken('')
        setError('Enter a valid access token to continue.')
      }
      throw err
    }
  }, [token])

  async function openPreview(event) {
    event.preventDefault()
    const value = new FormData(event.currentTarget).get('token').trim()
    setBusy(true)
    setError('')
    try {
      await request('/applications/page', { headers: { Authorization: 'Bearer ' + value } })
      setToken(value)
    } catch (err) { setError(err.message) }
    finally { setBusy(false) }
  }

  if (!token) return <main className="workspace">
    <h1>Application preview</h1>
    <form className="editor-card" onSubmit={openPreview}>
      <div className="editor-fields"><label>Access token
        <input type="password" name="token" autoComplete="off" required/>
      </label></div>
      <button disabled={busy} className="primary-action">{busy ? 'Opening…' : 'Open applications'}</button>
      {error && <p role="alert" className="auth-error">{error}</p>}
    </form>
  </main>

  return <>
    <header className="app-header"><div className="header-inner">
      <Link to="/applications" className="wordmark"><BrandWordmark/></Link>
      <button type="button" onClick={() => setToken('')}>Close preview</button>
    </div></header>
    <Routes>
      <Route path="/applications" element={<ApplicationBoard api={api}/>}/>
      <Route path="/applications/new" element={<ApplicationDetail key="new" api={api} creating/>}/>
      <Route path="/applications/:id" element={<ExistingApplication api={api}/>}/>
      <Route path="/applications/:id/research" element={<ExistingApplication api={api} research/>}/>
      <Route path="*" element={<Navigate replace to="/applications"/>}/>
    </Routes>
  </>
}
