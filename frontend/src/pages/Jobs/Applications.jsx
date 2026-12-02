import { statuses, label, localTime } from './components/applicationFields.js'
import JobFields from './components/JobFields.jsx'
import CompanyResearch from './components/CompanyResearch.jsx'
import { mergePosting } from './components/mergePosting.js'
import AiDocumentImport from '../../components/AiDocumentImport.jsx'
import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import './applications.css'

export function ApplicationBoard({ api }) {
  const [params, setParams] = useSearchParams()
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const query = params.toString()
  useEffect(() => {
    let active = true
    api('/applications/page?' + query).then(data => {
      if (active) { setResult({ ...data, query }); setError('') }
    }).catch(err => { if (active) setError(err.message) })
    return () => { active = false }
  }, [api, query])
  function filter(key,value) {
    const next = new URLSearchParams(params)
    next.delete('page')
    if (value) next.set(key,value)
    else next.delete(key)
    setError('')
    setParams(next, { replace: key !== 'page' })
  }
  const loaded = result?.query === query
  return <main className="workspace board">
    <header className="board-heading"><h1>Applications</h1>{loaded && <span>{result.total} total</span>}
      <Link className="primary-action" to="/applications/new">Add application</Link></header>
    <div className="board-tools">
      <div className="board-search"><input type="search" aria-label="Search by position or company" placeholder="Search by position or company" value={params.get('q') || ''} onChange={e => filter('q',e.target.value)}/></div>
      <div className="board-options"><select aria-label="Application status" value={params.get('status') || ''} onChange={e => filter('status',e.target.value)}><option value="">All statuses</option>{statuses.map(s => <option key={s} value={s}>{label(s)}</option>)}</select>
      {['from','to'].map(key => <label key={key}>Applied {key}<input type="date" value={params.get(key) || ''} onChange={e => filter(key,e.target.value)}/></label>)}</div>
    </div>
    {error ? <p role="alert" className="auth-error">{error}</p> : !loaded ? <p role="status">Loading applications…</p> : <>
      <div className="application-grid">{result.items.map(item => <Link key={item.id} to={'/applications/' + item.id + '?' + query} className="application-card" data-status={item.status}>
        <span>{item.company}</span><h2>{item.position}</h2>
        <small>{item.applied_at ? 'Applied ' + new Date(item.applied_at).toLocaleDateString(undefined,{dateStyle:'medium',timeZone:'UTC'}) : item.status === 'pending' ? 'Not yet applied' : 'Applied date unspecified'}</small>
        <strong>{label(item.status)}</strong></Link>)}</div>
      {!result.items.length && <p className="empty-state">No applications found.</p>}
      {result.pages > 1 && <nav className="page-numbers" aria-label="Application pages">{Array.from({length:result.pages},(_,i) =>
        <button key={i} aria-label={'Page ' + (i+1)} aria-current={result.page === i+1 ? 'page' : undefined} onClick={() => filter('page',String(i+1))}>{i+1}</button>)}</nav>}
    </>}
  </main>
}

export function ApplicationDetail({ api, creating = false, research = false }) {
  const { id } = useParams()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const path = '/applications/' + id
  const [row, setRow] = useState(creating ? { status: 'pending' } : null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [version, setVersion] = useState(0)
  useEffect(() => {
    if (creating) return
    let active = true
    api(path).then(data => { if (active) setRow(data) })
      .catch(err => { if (active) setError(err.message) })
    return () => { active = false }
  }, [api, creating, path])

  async function save(data, openResume) {
    const updated = await api(creating ? '/applications' : path, creating ? 'POST' : 'PATCH', data)
    if (openResume) {
      const builder = updated.documents.find(doc => doc.document_type === 'resume')?.source_resume_id || updated.draft_resume_id
      navigate(builder ? '/resumes/' + builder : '/resumes/new?applicationId=' + updated.id)
      return
    }
    if (creating) { navigate('/applications/' + updated.id, { replace: true }); return }
    setRow(updated)
    setVersion(value => value + 1)
    setNotice('Application updated.')
  }

  async function remove() {
    if (!window.confirm(`Delete the ${row.position} application at ${row.company} and its résumé if used only here?`)) return
    setBusy(true)
    setError('')
    try {
      await api(path, 'DELETE')
      navigate('/applications?' + params, { replace: true })
    } catch (err) { setError(err.message); setBusy(false) }
  }

  return <main className="workspace board">
    <Link to={'/applications?' + params}>← Applications</Link>
    {row ? <>
      {!creating && <p>{row.company}</p>}<h1>{creating ? 'Add application' : row.position}</h1>
      <section className="editor-card application-flow">
        {!creating && <nav className="application-tabs" aria-label="Application tabs">
          <Link to={{ pathname: path, search: params.toString() }} aria-current={!research ? 'page' : undefined}>Details</Link>
          <Link to={{ pathname: path + '/research', search: params.toString() }} aria-current={research ? 'page' : undefined}>Research company</Link>
        </nav>}
        {research ? <CompanyResearch api={api} row={row}/> :
          <Editor key={version} job={row} api={api} save={save} creating={creating}
            busy={busy} setBusy={setBusy} onCleared={setRow} onChange={() => setNotice('')}/>}
        {notice && <p role="status" className="success">{notice}</p>}
      </section>
      {!creating && !research && <div className="editor-actions"><button type="button" disabled={busy} onClick={remove}>Delete application</button></div>}
    </> : !error && <p role="status">Loading application.</p>}
    {error && <p role="alert" className="auth-error">{error}</p>}
  </main>
}

function Editor({ job, api, save, creating, busy, setBusy, onCleared, onChange }) {
  const [status, setStatus] = useState(job.status)
  const [error, setError] = useState('')
  const formRef = useRef(null)
  const [posting, setPosting] = useState(null)
  const [importVersion, setImportVersion] = useState(0)

  async function importPosting(source) {
    const current = new FormData(formRef.current)
    const parsed = await api('/ai/job', 'POST', source)
    const merged = mergePosting(current, parsed)
    for (const key of ['applied_at', 'follow_up_at']) {
      if (job.id && merged[key]) merged[key] = new Date(merged[key]).toISOString()
    }
    setPosting(merged)
    setImportVersion(version => version + 1)
  }
  async function submit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const changes = {}
    for (const [key, value] of Array.from(form.entries())) {
      if (key === 'resume') {
        if (!value.name) form.delete(key)
        continue
      }
      if (key === 'resume_document_id') continue
      const isDate = key === 'applied_at' || key === 'follow_up_at'
      const previous = isDate && job[key] ? localTime(job[key]) : String(job[key] ?? '')
      const parsed = value && isDate ? new Date(value).toISOString() : value || null
      if (value !== previous) changes[key] = parsed
      if (creating && parsed !== null) form.set(key, parsed)
      if (!creating || parsed === null) form.delete(key)
    }
    if (!creating) form.set('fields', JSON.stringify(changes))
    setBusy(true)
    setError('')
    try { await save(form, event.nativeEvent.submitter?.value === 'resume') }
    catch (err) { setError(err.message) }
    finally { setBusy(false) }
  }
  return <>
    <details className="posting-import"><summary>Import job posting</summary>
      <AiDocumentImport allowUrl label="Job posting (HTML, text, or PDF)" action="Fill job details"
        disabled={busy} onBusy={setBusy} importFile={importPosting}/>
      {importVersion > 0 && <p role="status">Review the imported details before saving.</p>}
    </details>
    <form ref={formRef} onSubmit={submit} onChange={onChange}>
    <div className="section-heading"><h2>Application details</h2>
      <button className="primary-action" disabled={busy}>{busy ? 'Saving…' : creating ? 'Add application' : 'Save changes'}</button></div>
    <JobFields job={{ ...job, ...posting }} version={importVersion} status={status} onStatus={setStatus} busy={busy} api={api}
      onClearing={setBusy} onCleared={onCleared}/>
    {error && <p role="alert" className="auth-error">{error}</p>}
    </form>
  </>
}
