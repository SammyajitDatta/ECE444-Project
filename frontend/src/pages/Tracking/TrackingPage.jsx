import { Link, useNavigate } from 'react-router'
import AiDocumentImport from '../../components/AiDocumentImport.jsx'
import { documentTypes as types } from '../Jobs/components/ApplicationDocuments.jsx'
import JobFields from '../Jobs/components/JobFields.jsx'
import { mergePosting } from '../Jobs/components/mergePosting.js'
import { useEffect, useMemo, useRef, useState } from 'react'
import { authenticatedClient } from '../../api/profile.js'

function DocumentRow({ doc, api, onRename, onDelete }) {
  const [editing, setEditing] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function rename(event) {
    event.preventDefault()
    const body = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try {
      onRename(await api('/documents/' + doc.id, 'PATCH', body))
      setEditing(false)
    } catch (err) { setError(err.message) }
    finally { setBusy(false) }
  }
  async function remove() {
    if (!window.confirm('Delete "'+doc.title+'" from Documents and all applications using it?')) return
    setBusy(true)
    setError('')
    try {
      await api('/documents/'+doc.id, 'DELETE')
      onDelete(doc.id)
    } catch (err) { setError(err.message) }
    finally { setBusy(false) }
  }
  async function download() {
    setError('')
    setBusy(true)
    try {
      const file = await api('/documents/' + doc.id + '/download', 'GET', undefined, true)
      const link = document.createElement('a')
      link.href = URL.createObjectURL(file)
      link.download = (doc.title || doc.original_filename || 'document').toLowerCase().endsWith('.pdf') ? (doc.title || doc.original_filename) : (doc.title || 'document') + '.pdf'
      link.click()
      setTimeout(() => URL.revokeObjectURL(link.href), 1000)
    } catch (err) { setError(err.message) }
    finally { setBusy(false) }
  }
  return <li>
    {editing ? <form onSubmit={rename} className="entry-controls">
      <input aria-label="Document name" name="title" defaultValue={doc.title} required maxLength={220} autoFocus />
      <button disabled={busy}>Save name</button>
      <button type="button" disabled={busy} onClick={() => setEditing(false)}>Cancel</button>
    </form> : <div><strong>{doc.title || doc.original_filename}</strong><small>{types[doc.document_type] || doc.document_type} · {doc.original_filename}</small></div>}
    <div className="entry-controls">{doc.source_resume_id && <Link to={'/resumes/' + doc.source_resume_id}>Open builder</Link>}{!editing && <button disabled={busy} onClick={() => setEditing(true)}>Rename</button>}
      <button disabled={busy} onClick={download}>Download</button><button className="remove-action" disabled={busy} onClick={remove}>Delete</button></div>
    {error && <p className="auth-error" role="alert">{error}</p>}
  </li>
}

export default function TrackingPage({ token, application = false }) {
  const api = useMemo(() => authenticatedClient(token), [token])
  const navigate = useNavigate()
  const jobForm = useRef(null)
  const [docs, setDocs] = useState([])
  const [loading, setLoading] = useState(!application)
  const [listError, setListError] = useState('')
  const [reload, setReload] = useState(0)
  const [query, setQuery] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [formVersion, setFormVersion] = useState(0)
  const [posting, setPosting] = useState({})
  const [applicationStatus, setApplicationStatus] = useState('pending')
  const [companyNote, setCompanyNote] = useState('')
  const companyVersion = useRef(0)
  useEffect(() => {
    if (application) return
    let active = true
    api('/documents').then(rows => { if (active) { setDocs(rows); setListError('') } })
      .catch(err => { if (active) setListError(err.message) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [api, application, reload])

  async function matchCompany(event) {
    if (event.key !== 'Enter' || event.nativeEvent.isComposing) return
    event.preventDefault()
    const input = event.currentTarget
    const name = input.value.trim()
    if (!name) return
    const version = ++companyVersion.current
    try {
      const result = await api('/companies/lookup?name=' + encodeURIComponent(name))
      if (version !== companyVersion.current) return
      input.value = result.name || name
      setCompanyNote(result.name ? 'Matched ' + result.name : 'New company · added when you save')
    } catch (err) { if (version === companyVersion.current) setCompanyNote(err.message) }
  }

  async function submit(event) {
    event.preventDefault()
    const form = event.currentTarget
    const body = new FormData(form)
    const builder = event.nativeEvent.submitter?.dataset.builder
    const generate = event.nativeEvent.submitter?.value === 'generate'
    if (application) {
      for (const key of ['applied_at','follow_up_at']) {
        if (body.get(key)) body.set(key,new Date(body.get(key)).toISOString())
        else body.delete(key)
      }
    }
    for (const kind of Object.keys(types)) {
      if (body.get(kind) instanceof File && !body.get(kind).name) body.delete(kind)
    }
    companyVersion.current++
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const result = await api(application ? '/applications' : '/documents', 'POST', body)
      if (application) {
        navigate(generate ? (builder ? '/resumes/'+builder : '/resumes/new?applicationId='+result.id) : '/applications/'+result.id)
        return
      }
      setDocs(rows => [result, ...rows])
      setQuery('')
      form.reset()
      setNotice('Document uploaded.')
    } catch (err) { setError(err.message) }
    finally { setBusy(false) }
  }
  const filtered = docs.filter(doc => [doc.title, doc.original_filename, types[doc.document_type] || doc.document_type]
    .some(value => value?.toLowerCase().includes(query.trim().toLowerCase())))
  return <main className="workspace"><h1>{application ? 'Add application' : 'Documents'}</h1>
    <section className={"editor-card" + (application ? " application-flow" : "")}><div className="section-heading"><h2>{application ? 'Application details' : 'Upload a document'}</h2>{application && <button className="primary-action" form="tracking-form" disabled={busy}>Add application</button>}</div>
      {application && <details className="posting-import"><summary>Import job posting</summary><AiDocumentImport allowUrl label="Job posting (HTML, text, or PDF)" action="Fill job details"
        disabled={busy} onBusy={setBusy} importFile={async data => {
          const current = new FormData(jobForm.current)
          const job = await api('/ai/job', 'POST', data)
          setPosting(mergePosting(current, { ...job, source_url: job.source_url || data.url }))
          setFormVersion(v => v + 1)
          companyVersion.current++
          setCompanyNote('')
          setNotice('Review the job details before saving.')
        }}/></details>}
      <form id="tracking-form" ref={jobForm} onSubmit={submit}>
        {application ? <JobFields job={posting} status={applicationStatus} onStatus={setApplicationStatus} busy={busy} api={api} version={formVersion}
          companyProps={{onKeyDown:matchCompany, title:'Press Enter to check the company directory', onChange:()=>{companyVersion.current++;setCompanyNote('')}}}
          companyNote={companyNote}/> : <fieldset className="editor-fields" disabled={busy}>
          <label>Document name <input name="title" required maxLength={220} /></label>
          <label>Document type <select name="document_type">{Object.entries(types).map(([kind,label]) => <option key={kind} value={kind}>{label}</option>)}</select></label>
          <label className="wide">PDF file <input type="file" name="file" required accept=".pdf,application/pdf" /></label>
        </fieldset>}{!application && <small className="field-note">PDF uploads up to 20 MiB each.</small>}
      {error && <p role="alert" className="auth-error">{error}</p>}
      {!application && <div className="editor-actions"><button className="primary-action" disabled={busy || loading}>Upload document</button></div>}
      </form>{notice && <p className="success" role="status">{notice}</p>}
    </section>
    {!application && <section className="editor-card tracking-list">
      <div className="section-heading"><h2>Your documents</h2></div>
      {!application && <div className="editor-fields"><label>Search documents<input type="search" value={query} onChange={e => setQuery(e.target.value)} /></label></div>}
      {listError && <p role="alert">{listError} <button onClick={() => { setLoading(true); setReload(n => n + 1) }}>Retry</button></p>}
      {loading ? <p role="status">Loading documents…</p> : <ul className="entry-list">{filtered.map(doc => <DocumentRow key={doc.id} doc={doc} api={api}
        onDelete={id=>setDocs(rows=>rows.filter(row=>row.id!==id))} onRename={updated => setDocs(rows => rows.map(row => row.id === updated.id ? updated : row))} />)}</ul>}
      {!loading && !listError && !filtered.length && <p className="empty-state">{query ? 'No matching documents.' : 'No documents uploaded yet.'}</p>}
    </section>}
  </main>
}

