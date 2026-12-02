import { LinesEditor } from '../Profile/components/RelatedFields.jsx'
import { splitLines } from '../Profile/sections.js'
import { InterviewNotes, InterviewOrder, InterviewSchedule, interviewStatuses, sortedInterviews } from './Interviews.jsx'
import { applicationFields, statuses, label, localTime } from './components/applicationFields.js'
import Outreach from './components/Outreach.jsx'
import CompanyResearch from './components/CompanyResearch.jsx'
import JobFields from './components/JobFields.jsx'
import { useEffect, useMemo, useState } from 'react'
import { Link, Navigate, useLocation, useNavigate, useParams, useSearchParams } from 'react-router'
import { authenticatedClient } from '../../api/profile.js'
import './applications.css'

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

const interviewFields = [
  ['title','Interview title','text',220], ['round_number','Round','number'],
  ['status','Interview status',interviewStatuses],
  ['start_at','Start time','datetime-local'], ['end_at','End time','datetime-local'], ['location','Location','text',250],
  ['meeting_url','Meeting link','url'], ['preparation_notes','Preparation notes','textarea'], ['feedback','Feedback','textarea'],
]

function Editor({ fields, record, save, cancel, generate, api, onCleared }) {
  const [error,setError] = useState('')
  const [busy,setBusy] = useState(false)
  const [status,setStatus] = useState(record.status || 'pending')
  const [online,setOnline]=useState(record.location?.trim().toLowerCase()==='online')
  const [place,setPlace]=useState(online ? '' : record.location || '')
  const [questions,setQuestions]=useState(()=>(record.questions || []).map(content=>({content})))
  const [questionDraft,setQuestionDraft]=useState('')
  const [hasStart,setHasStart]=useState(Boolean(record.start_at))
  const initial = (key,type) => type === 'datetime-local' && record[key] ? localTime(record[key]) : record[key] ?? (Array.isArray(type) ? type[0] : '')
  async function submit(event) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const body = {}
    if (fields === applicationFields) {
      for (const key of ['employment_type','salary_min','salary_max','salary_currency','salary_period']) {
        const value = data.get(key) || null
        if (value !== (record[key] ?? null)) body[key] = value
      }
    }
    for (const [key,,type] of fields) {
      const value = data.get(key)
      if (fields === applicationFields && value === String(initial(key,type))) continue
      body[key] = !value ? null : type === 'datetime-local' ? new Date(value).toISOString() : value
    }
    if(fields===interviewFields) {
      body.questions=[...questions.map(row=>row.content),...splitLines(questionDraft)]
      body.location=online ? 'Online' : place.trim() || null
    }
    setBusy(true)
    setError('')
    try {
      const openingResume = event.nativeEvent.submitter?.value === 'generate'
      const builder = event.nativeEvent.submitter?.dataset.builder
      const files = new FormData()
      for (const [key, value] of data) {
        if ((value instanceof File && value.name) || key.endsWith('_document_id')) files.set(key, value)
      }
      if (Array.from(files.keys()).length) {
        files.set('fields', JSON.stringify(body))
        await save(files)
      } else if (!openingResume || Object.keys(body).length) await save(body)
      if (openingResume) generate(builder)
    } catch (err) { setError(err.message) }
    finally { setBusy(false) }
  }
  return <form onSubmit={submit}><div className="section-heading"><h2>{generate ? 'Application details' : 'Interview details'}</h2>
    <button className="primary-action" disabled={busy}>{busy ? 'Saving…' : 'Save changes'}</button></div>
    {error && <p role="alert" className="auth-error">{error}</p>}{generate ? <JobFields onClearing={setBusy} onCleared={onCleared} job={record} status={status} onStatus={setStatus} busy={busy} api={api}/> :
      <fieldset className="editor-fields" disabled={busy}>{fields.map(([key,name,type,maxLength]) => {
    const props = { name:key, defaultValue:initial(key,type), required:['title','position','company','status'].includes(key) }
    if(key==='location')return <div key={key} className="interview-place"><label>Location<input name="location" maxLength={250} disabled={online} value={online ? 'Online' : place} onChange={e=>setPlace(e.target.value)}/></label>
      <label className="online-check"><input type="checkbox" checked={online} onChange={e=>setOnline(e.target.checked)}/> Online interview</label></div>
    return <label key={key} className={type === 'textarea' ? 'wide' : ''}><span>{name} {props.required && <small className="required-label">Required</small>}</span>
      {Array.isArray(type) ? <select name={key} required={props.required} value={status} onChange={e => setStatus(e.target.value)}>{type.map(s => <option key={s} value={s} disabled={!hasStart && s !== 'pending'}>{label(s)}</option>)}</select> :
        type === 'textarea' ? <textarea {...props} rows={3}/> : <input {...props} type={type} onChange={key === 'start_at' ? e => {
          const timed=Boolean(e.target.value)
          setHasStart(timed)
          if(!timed)setStatus('pending')
          else if(!hasStart && status==='pending')setStatus('scheduled')
        } : undefined} maxLength={maxLength} min={type === 'number' ? 1 : undefined}/>}</label>
  })}<div className="wide"><LinesEditor questions rows={questions} onChange={setQuestions} draft={questionDraft} setDraft={setQuestionDraft}/></div></fieldset>}
    {cancel && <div className="editor-actions"><button type="button" disabled={busy} onClick={cancel}>Cancel</button></div>}</form>
}

export function ApplicationDetail({ token }) {
  const { id, tab='details' } = useParams()
  if (!['details','interviews','research','outreach'].includes(tab)) return <Navigate replace to={'/applications/'+id}/>
  return <Detail key={id+'/'+tab} token={token} id={id} tab={tab}/>
}

function Detail({ token,id,tab }) {
  const api = useMemo(() => authenticatedClient(token), [token])
  const navigate = useNavigate()
  const path = '/applications/' + id
  const [params] = useSearchParams()
  const [row,setRow] = useState(null)
  const [version,setVersion] = useState(0)
  const [order,setOrder] = useState('asc')
  const {hash}=useLocation()
  const [editor,setEditor] = useState(null)
  const [notice,setNotice] = useState('')
  const [error,setError] = useState('')
  useEffect(() => {
    let active = true
    api(path).then(data => { if (active) setRow(data) }).catch(err => { if (active) setError(err.message) })
    return () => { active = false }
  }, [api,path])
  const loaded=Boolean(row)
  useEffect(()=>{
    if (!loaded || tab!=='interviews' || !/^#interview-\d+$/.test(hash))return
    const target=document.getElementById(hash.slice(1))
    target?.focus({preventScroll:true})
    target?.scrollIntoView({block:'center'})
  },[loaded,tab,hash])
  async function save(body) {
    const interview = tab === 'interviews'
    const url = interview ? path + '/interviews' + (editor.id ? '/' + editor.id : '') : path
    setRow(await api(url, interview ? (editor.id ? 'PUT' : 'POST') : 'PATCH', body))
    setEditor(null)
    setVersion(value=>value+1)
    setNotice(interview ? 'Interview saved.' : 'Application updated.')
  }
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState('')
  async function deleteApplication() {
    if (!window.confirm(`Permanently delete the ${row.position} application at ${row.company}? This deletes its interviews, research, outreach, linked resume draft and PDFs used only here.`)) return
    setDeleting(true)
    setDeleteError('')
    try {
      await api(path, 'DELETE')
      navigate('/applications?' + params, { replace: true })
    } catch (err) {
      setDeleteError(err.message)
      setDeleting(false)
    }
  }
  const canResearch = row?.company?.trim() && row?.position?.trim()
  if (row && tab === 'research' && !canResearch) return <Navigate replace to={{pathname:path,search:params.toString()}}/>
  const tabs = canResearch ? ['details','interviews','research','outreach'] : ['details','interviews','outreach']
  return <main className="workspace board"><Link to={'/applications?' + params}>← Applications</Link>
    {error ? <p role="alert">{error}</p> : !row ? <p>Loading application…</p> : <>
    <p>{row.company}</p><h1>{row.position}</h1>
    <section className="editor-card application-flow">
    <nav className="application-tabs" aria-label="Application tabs">{tabs.map(key =>
      <Link key={key} aria-current={tab===key ? 'page' : undefined} to={{pathname:key==='details' ? path : path+'/'+key,search:params.toString()}}>{key === 'research' ? 'Research company' : label(key)}</Link>)}</nav>
    {tab === 'outreach' ? <Outreach api={api} row={row}/> : tab === 'research' ? <CompanyResearch api={api} row={row}/> : tab === 'details' ? <Editor key={version} onCleared={setRow} fields={applicationFields} record={row} save={save}
      api={api} generate={resume => {
        navigate(resume ? '/resumes/' + resume : '/resumes/new?applicationId=' + row.id)
      }}/> : <>
      <div className="interview-actions"><button className="primary-action" onClick={()=>{setEditor({});setNotice('')}}>Add interview</button>
        <InterviewOrder value={order} change={setOrder}/></div>
      {editor && !editor.id && <Editor key="new" fields={interviewFields} record={editor} save={save} cancel={()=>setEditor(null)}/>}
      <ul className="interview-list">{sortedInterviews(row.interviews,order).map(item=><li className="interview-card" key={item.id} id={'interview-'+item.id} tabIndex={-1}>
        {editor?.id===item.id ? <Editor key={item.id} fields={interviewFields} record={editor} save={save} cancel={()=>setEditor(null)}/> : <>
        <div className="interview-heading"><div><h2>{item.title || 'Interview'}</h2><span>{[label(item.status),item.round_number && 'Round '+item.round_number].filter(Boolean).join(' · ')}</span></div>
        <button type="button" aria-expanded={editor?.id===item.id} onClick={()=>{setEditor(item);setNotice('')}}>Edit interview</button></div>
        <InterviewSchedule item={item}/>
        <InterviewNotes item={item} api={api}/>
        </>}
      </li>)}</ul>
      {!row.interviews.length && !editor && <p>No interviews yet.</p>}
    </>}{notice && <p className="success" role="status">{notice}</p>}</section>
    {tab === 'details' && <div className="editor-actions"><button className="remove-action" disabled={deleting} onClick={deleteApplication}>
      {deleting ? 'Deleting…' : 'Delete application'}</button>{deleteError && <span role="alert">{deleteError}</span>}</div>}</>}
  </main>
}
