import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { authenticatedClient } from '../../api/profile.js'
import { label, localTime } from './components/applicationFields.js'

export const interviewStatuses = ['pending','scheduled','rescheduled','completed','cancelled','no_show']

export function sortedInterviews(rows, order) {
  return [...rows].sort((a,b) => {
    const pending = Number(a.status === 'pending') - Number(b.status === 'pending')
    if (pending) return pending
    if (!a.start_at || !b.start_at) return Number(!a.start_at) - Number(!b.start_at) || a.id - b.id
    return (Date.parse(a.start_at) - Date.parse(b.start_at)) * (order === 'desc' ? -1 : 1) || a.id - b.id
  })
}

export function InterviewOrder({ value, change }) {
  return <label>Sort by start time<select value={value} onChange={e=>change(e.target.value)}>
    <option value="asc">Earliest first</option><option value="desc">Latest first</option></select></label>
}

const dateTime = new Intl.DateTimeFormat(undefined,{weekday:'short',month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit'})
function when(value) {
  return value ? <time dateTime={value}>{dateTime.format(new Date(value))}</time> : 'Pending'
}

export function InterviewSchedule({item}) {
  const link=/^https?:\/\//i.test(item.meeting_url || '')
  const online=item.location?.trim().toLowerCase()==='online'
  return <dl className="interview-schedule">
    <div><dt>Starts</dt><dd>{when(item.start_at)}</dd></div>
    <div><dt>Ends</dt><dd>{item.end_at ? when(item.end_at) : 'Unspecified'}</dd></div>
    {!(online && link) && <div><dt>Location</dt><dd>{item.location || 'Unspecified'}</dd></div>}
    {link && <div><dt>Meeting</dt><dd><a href={item.meeting_url} target="_blank" rel="noreferrer">Join meeting ↗</a></dd></div>}
  </dl>
}

export function InterviewNotes({item, api}) {
  const [error,setError]=useState('')
  const extras=[
    ['Interviewers',item.interviewer_names?.join(', ')],['Interviewer emails',item.interviewer_emails?.join(', ')],
    ['Preparation notes',item.preparation_notes?.trim()],['Feedback',item.feedback?.trim()],
    ['Questions',item.questions?.length ? <ul>{item.questions.map((question,i)=><li key={i}>{question}?</li>)}</ul> : null],
    ['Meeting ID',item.meeting_id],
    ['Outcome',item.outcome],['Follow up',item.follow_up_at && when(item.follow_up_at)],
  ].filter(([,value])=>value)
  async function download(){
    try {
      const blob=await api('/documents/'+item.transcript_document_id+'/download','GET',undefined,true)
      const a=document.createElement('a')
      a.href=URL.createObjectURL(blob);a.download='transcript.pdf';a.click()
      setTimeout(()=>URL.revokeObjectURL(a.href),1000)
    }catch(err){setError(err.message)}
  }
  if(!extras.length && !item.transcript_document_id)return null
  return <details className="interview-notes"><summary>Interview notes &amp; details</summary>
    <dl>{extras.map(([name,value])=>
      <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>
    {item.transcript_document_id && <button type="button" onClick={download}>Download transcript</button>}{error && <p role="alert">{error}</p>}
  </details>
}

export default function InterviewsPage({token}) {
  const api=useMemo(()=>authenticatedClient(token),[token])
  const [rows,setRows]=useState(null),[error,setError]=useState('')
  const [params,setParams]=useSearchParams()
  useEffect(()=>{
    let active=true
    api('/interviews').then(items=>{if(active)setRows(items)}).catch(err=>{if(active)setError(err.message)})
    return ()=>{active=false}
  },[api])
  const get=key=>params.get(key)||''
  function filter(key,value){
    const next=new URLSearchParams(params)
    if(value)next.set(key,value)
    else next.delete(key)
    setParams(next,{replace:true})
  }
  const from=get('from'),to=get('to'),order=get('order') || 'desc'
  const invalid=from && to && from>to
  const matches=sortedInterviews((rows || []).filter(item=>{
    const day=item.start_at && localTime(item.start_at).slice(0,10)
    return ['company','position'].every(key=>(item[key]||'').toLowerCase().includes(get(key).trim().toLowerCase())) &&
      (!get('status') || item.status===get('status')) && (!from || day && day>=from) && (!to || day && day<=to)
  }),order)
  return <main className="workspace board"><h1>Interviews</h1>
    <section className="editor-card interview-filters" aria-label="Filter interviews">
      {['company','position'].map(key=><label key={key}>{label(key)}<input type="search" placeholder={'Search by '+key} value={get(key)} onChange={e=>filter(key,e.target.value)}/></label>)}
      <label>Status<select value={get('status')} onChange={e=>filter('status',e.target.value)}><option value="">All statuses</option>
        {interviewStatuses.map(s=><option key={s} value={s}>{label(s)}</option>)}</select></label>
      <label>From<input type="date" max={to || undefined} value={from} onChange={e=>filter('from',e.target.value)}/></label>
      <label>Through<input type="date" min={from || undefined} value={to} onChange={e=>filter('to',e.target.value)}/></label>
      <InterviewOrder value={order} change={v=>filter('order',v)}/>
    </section>
    {error ? <p role="alert">{error}</p> : invalid ? <p role="alert">The end date must be on or after the start date.</p> : !rows ? <p role="status">Loading interviews…</p> :
      matches.length ? <ul className="interview-list">{matches.map(item=><li key={item.id} className="interview-card interview-result">
        <span>{item.company} · {item.position}</span><h2><Link className="interview-target" to={'/applications/'+item.application_id+'/interviews#interview-'+item.id}>{item.title || 'Interview'}</Link></h2>
        <strong>{label(item.status)}</strong><InterviewSchedule item={item}/></li>)}</ul> :
      <p>{rows.length ? 'No interviews match these filters.' : 'No interviews yet.'}</p>}
  </main>
}
