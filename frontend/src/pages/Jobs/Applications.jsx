import JobFields from './components/JobFields.jsx'
import { listFields } from './components/listFields.js'
import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { authenticatedClient } from '../../api/profile.js'
import './applications.css'

const statuses = ['pending','applied','screening','interviewing','assessment','offer','accepted','rejected','withdrawn','closed']
const statusLabels = { rejected: 'Employer declined', withdrawn: 'I declined / withdrew' }
const label = value => statusLabels[value] || value.replaceAll('_', ' ').replace(/^./, char => char.toUpperCase())

export function ApplicationBoard({ token }) {
  const api = useMemo(() => authenticatedClient(token), [token])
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

const applicationFields = [
  ['company','Company','text',220], ['position','Position','text',220], ['status','Status',statuses],
  ['location','Location','text',220], ['source_url','Job posting URL','url'], ['applied_at','Applied on','datetime-local'],
  ['follow_up_at','Follow up','datetime-local'], ['description','Job description','textarea'], ['notes','Application notes','textarea'],
]
const interviewFields = [
  ['title','Interview title','text',220], ['round_number','Round','number'], ['interview_type','Interview type','text',60],
  ['status','Interview status',['scheduled','completed','cancelled','rescheduled','no_show']],
  ['start_at','Start time','datetime-local'], ['end_at','End time','datetime-local'], ['location','Location','text',250],
  ['meeting_url','Meeting link','url'], ['preparation_notes','Preparation notes','textarea'], ['feedback','Feedback','textarea'],
]

function localTime(value) {
  const date = new Date(value)
  return new Date(date.getTime() - date.getTimezoneOffset()*60000).toISOString().slice(0,16)
}

function Editor({ fields, record, save, cancel, generate }) {
  const [error,setError] = useState('')
  const [busy,setBusy] = useState(false)
  const initial = (key,type) => type === 'datetime-local' && record[key] ? localTime(record[key]) : record[key] ?? (Array.isArray(type) ? type[0] : '')
  async function submit(event) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const body = {}
    if (fields === applicationFields) {
      for (const key of Object.keys(listFields)) {
        const values = data.getAll(key).map(value => value.trim()).filter(Boolean)
        if (JSON.stringify(values) !== JSON.stringify(record[key] || [])) body[key] = values
      }
      for (const key of ['employment_type','salary_min','salary_max']) {
        const value = data.get(key) || null
        if (value !== (record[key] ?? null)) body[key] = value
      }
    }
    for (const [key,,type] of fields) {
      const value = data.get(key)
      if (fields === applicationFields && value === String(initial(key,type))) continue
      body[key] = !value ? null : type === 'datetime-local' ? new Date(value).toISOString() : value
    }
    setBusy(true)
    setError('')
    try {
      const openingResume = event.nativeEvent.submitter?.value === 'generate'
      if (!openingResume || Object.keys(body).length) await save(body)
      if (openingResume) generate()
    } catch (err) { setError(err.message) }
    finally { setBusy(false) }
  }
  return <form onSubmit={submit}><fieldset className="editor-fields" disabled={busy}>{fields.map(([key,name,type,maxLength]) => {
    const props = { name:key, defaultValue:initial(key,type), required:['title','position','company','status'].includes(key) }
    return <label key={key} className={type === 'textarea' ? 'wide' : ''}><span>{name} {props.required && <small className="required-label">Required</small>}</span>
      {Array.isArray(type) ? <select {...props}>{type.map(s => <option key={s} value={s}>{label(s)}</option>)}</select> :
        type === 'textarea' ? <textarea {...props} rows={3}/> : <input {...props} type={type} maxLength={maxLength} min={type === 'number' ? 1 : undefined}/>}</label>
  })}{fields === applicationFields && <JobFields job={record}/>}</fieldset>{error && <p role="alert" className="auth-error">{error}</p>}
    <div className="editor-actions"><button className="primary-action" disabled={busy}>{busy ? 'Saving…' : 'Save changes'}</button>
    {generate && <button type="submit" value="generate" disabled={busy}>Generate resume for this job</button>}
    {cancel && <button type="button" disabled={busy} onClick={cancel}>Cancel</button>}</div></form>
}

export function ApplicationDetail({ token }) {
  const { id } = useParams()
  return <Detail key={id} token={token} id={id}/>
}

function Detail({ token,id }) {
  const api = useMemo(() => authenticatedClient(token), [token])
  const navigate = useNavigate()
  const path = '/applications/' + id
  const [params] = useSearchParams()
  const [row,setRow] = useState(null)
  const [tab,setTab] = useState('details')
  const [editor,setEditor] = useState(null)
  const [notice,setNotice] = useState('')
  const [error,setError] = useState('')
  useEffect(() => {
    let active = true
    api(path).then(data => { if (active) setRow(data) }).catch(err => { if (active) setError(err.message) })
    return () => { active = false }
  }, [api,path])
  async function save(body) {
    const interview = tab === 'interviews'
    const url = interview ? path + '/interviews' + (editor.id ? '/' + editor.id : '') : path
    setRow(await api(url, interview ? (editor.id ? 'PUT' : 'POST') : 'PATCH', body))
    setEditor(null)
    setNotice(interview ? 'Interview saved.' : 'Application updated.')
  }
  return <main className="workspace board"><Link to={'/applications?' + params}>← Applications</Link>
    {error ? <p role="alert">{error}</p> : !row ? <p>Loading application…</p> : <>
    <p>{row.company}</p><h1>{row.position}</h1>
    <section className="editor-card">
    <div className="entry-controls">{(row.status === 'interviewing' ? ['details','interviews'] : ['details']).map(key =>
      <button key={key} aria-pressed={tab === key} onClick={() => { setTab(key); setEditor(null); setNotice('') }}>{label(key)}</button>)}</div>
    {tab === 'details' ? <Editor key={JSON.stringify(row)} fields={applicationFields} record={row} save={save}
      generate={() => navigate('/resumes/new?applicationId=' + row.id)}/> : <>
      <ul className="entry-list">{row.interviews.map(item => <li key={item.id}><div><strong>{item.title || 'Interview'}</strong>
        <small>{item.start_at ? new Date(item.start_at).toLocaleString() : 'Time pending'} · {label(item.status)}</small>
        {item.meeting_url && /^https?:\/\//i.test(item.meeting_url) && <a href={item.meeting_url} target="_blank" rel="noreferrer">Meeting link</a>}</div>
        <button onClick={() => { setEditor(item); setNotice('') }}>Edit interview</button>
        <details className="interview-notes">
          <summary>Preparation notes</summary>
          <p>{item.preparation_notes?.trim() || 'No preparation notes yet.'}</p>
        </details></li>)}</ul>
      {editor ? <Editor key={editor.id || 'new'} fields={interviewFields} record={editor} save={save} cancel={() => setEditor(null)}/> :
        <button className="primary-action" onClick={() => { setEditor({}); setNotice('') }}>Add interview</button>}
    </>}{notice && <p className="success" role="status">{notice}</p>}</section></>}
  </main>
}
