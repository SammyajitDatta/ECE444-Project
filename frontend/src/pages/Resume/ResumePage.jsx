import { Link, useLocation, useNavigate, useParams } from 'react-router'
import { useEffect, useMemo, useRef, useState } from 'react'
import { authenticatedClient } from '../../api/profile.js'
import { entry, kinds, move, newDraft, reveal, section, styles, uid, upgradeCourses } from './draft.js'
import { renderWord } from './renderWord.js'
import { renderPdf } from './renderPdf.js'
import SectionEditor, { Field } from './SectionEditor.jsx'
import './resume.css'

async function portrait(file) {
  const img=await createImageBitmap(file)
  const canvas=document.createElement('canvas')
  canvas.width=canvas.height=256
  const ctx=canvas.getContext('2d'), size=Math.min(img.width,img.height)
  ctx.beginPath(); ctx.arc(128,128,128,0,2*Math.PI); ctx.clip()
  ctx.drawImage(img,(img.width-size)/2,(img.height-size)/2,size,size,0,0,256,256)
  img.close()
  return canvas.toDataURL('image/png')
}

function Preview({url}) {
  const [zoom,setZoom]=useState('page')
  const fragment=zoom==='page' ? 'view=Fit' : zoom==='fit' ? 'view=FitH' : 'zoom='+zoom
  return <aside className="resume-proof"><div className="resume-inline"><h3>Preview</h3>
    <label>Zoom <select value={zoom} onChange={e=>setZoom(e.target.value)}>
      <option value="page">Fit page</option><option value="fit">Fit width</option>{[40,50,65,75,85,100,125,150].map(n=><option key={n} value={n}>{n}%</option>)}</select></label></div>
    {url && <iframe key={zoom} title="Resume preview" src={url+'#toolbar=0&navpanes=0&'+fragment}/>}</aside>
}

function Editor({initial,id,initialRevision,api,profile,application,canAttach,onSaved,onAttached}) {
  const applicationId=application?.id
  const [revision,setRevision]=useState(initialRevision)
  const [saved,setSaved]=useState(initialRevision ? initial : null)
  const [draft,setDraft]=useState(initial), [message,status]=useState(''), [err,error]=useState(''), [busy,lock]=useState(false)
  const [adding,setAdding]=useState(false)
  const [opened,setOpened]=useState(null)
  const [action,setAction]=useState(canAttach ? 'attach' : 'export')
  const actions={...(canAttach ? {attach:'Finish & attach'} : {}),download:'Download PDF',word:'Download Word (.docx)',export:'Export to Documents'}
  const [previewDraft,setPreviewDraft]=useState(initial)
  const [url,setUrl]=useState('')
  const templates=useRef(null)
  const pending=useRef(false)
  const dirty=draft!==(saved || initial)
  const patch=obj=>{status('');setDraft(d=>({...d,...obj}))}
  useEffect(()=>{
    let active=true
    renderPdf(previewDraft).then(blob=>{
      if(active)setUrl(URL.createObjectURL(blob))
    }).catch(err=>{if(active)error(err.message)})
    return ()=>{active=false}
  },[previewDraft])
  useEffect(()=>()=>{if(url)URL.revokeObjectURL(url)},[url])
  async function generate() {
    if (pending.current) return
    pending.current = true
    lock(true)
    error('')
    try {
      const { draft: generated } = await api('/ai/resume', 'POST', {
        application_id: applicationId, style: draft.style,
      })
      const next = { ...generated, title: draft.title === 'My resume' ? generated.title : draft.title,
        photo: draft.photo, bars: draft.bars, showContact: draft.showContact, contactLabels: draft.contactLabels ?? true }
      let pages
      await renderPdf(next, count => { pages = count })
      setDraft(next)
      setPreviewDraft(next)
      setAdding(false)
      status('Generated ' + pages + (pages === 1 ? ' page.' : ' pages. Review the length.') + ' Review and save.')
    } catch (e) { error(e.message) }
    finally { pending.current = false; lock(false) }
  }

  async function finish(action='save') {
    if(pending.current)return
    pending.current=true
    lock(true);error('')
    try {
      if(!draft.title.trim())throw new Error('Enter a resume name before saving.')
      if(action==='download' || action==='word'){
        const word=action==='word'
        const blob=word ? renderWord(draft) : await renderPdf(draft)
        const link=document.createElement('a')
        link.href=URL.createObjectURL(blob)
        link.download=draft.title.trim().replace(/[<>:"/\\|?*]/g,'_')+(word ? '.docx' : '.pdf')
        link.click()
        setTimeout(()=>URL.revokeObjectURL(link.href),1000)
        status((word ? 'Word document' : 'PDF') + ' downloaded' + (dirty ? ' · Unsaved changes' : ''))
        return
      }
      // A new layout also needs a fresh PDF when the stored draft content is identical.
      const result=await api('/resumes/'+id,'PUT',{draft:{...draft,layoutVersion:3},revision,application_id:applicationId || null})
      setRevision(result.revision);setSaved(draft);setPreviewDraft(draft)
      if(action!=='save'){
        const blob=await renderPdf(draft)
        const data=new FormData()
        data.set('file',blob,draft.title.trim().replace(/[<>:"/\\|?*]/g,'_')+'.pdf')
        data.set('revision',result.revision)
        if(action==='attach')data.set('application_id',applicationId)
        await api('/resumes/'+id+'/export','POST',data)
        if(action==='attach'){onAttached();return}
      }
      status(action==='export' ? 'PDF saved to Documents' : 'Saved')
      onSaved(id)
    }catch(e){error(e.message)}finally{pending.current=false;lock(false)}
  }
  useEffect(()=>{
    function shortcut(e){if((e.ctrlKey || e.metaKey) && e.key.toLowerCase()==='s'){e.preventDefault();if(!e.repeat)finish()}}
    function unload(e){if(dirty){e.preventDefault();e.returnValue=''}}
    window.addEventListener('keydown',shortcut)
    window.addEventListener('beforeunload',unload)
    return ()=>{window.removeEventListener('keydown',shortcut);window.removeEventListener('beforeunload',unload)}
  })
  function jump(target){
    const el=document.getElementById(target)
    if(!el)return
    if(el.tagName==='DETAILS')el.open=true
    el.scrollIntoView({block:'start'})
  }
  function addSection(kind) {
    const hidden=draft.sections.find(item=>!item.enabled && item.kind===kind)
    if(hidden){patch({sections:draft.sections.map(item=>item===hidden?{...item,enabled:true}:item)});setOpened(hidden.id);setAdding(false);reveal('resume-'+hidden.id,'start');return}
    const s=section(kind)
    if(kind==='summary')s.entries.push(entry(kind,{summary:profile.summary}))
    reveal('resume-'+s.id,'start');setOpened(s.id);patch({sections:[...draft.sections,s]});setAdding(false)
  }
  const active=draft.sections.filter(s=>s.enabled)
  return <main className="resume-editor">
    <header className="resume-toolbar"><div className="resume-bar"><div><small>Resume builder</small><input aria-label="Resume name" maxLength={180} value={draft.title} disabled={busy} onChange={e=>patch({title:e.target.value})}/></div>
      <div className="resume-inline"><small role="status">{busy?'Working…':message || (dirty?'Unsaved changes':saved?'Saved':'New draft')}</small>
        <button disabled={busy} title="Replace resume content with selected profile details" onClick={generate}>
          {applicationId ? 'Auto-fill for this job' : 'Auto-fill from profile'}</button>
        <button className={canAttach ? undefined : "primary-action"} disabled={busy} onClick={()=>finish()} title="Save draft (Ctrl+S)">Save</button>
        <div className="resume-action"><button className="primary-action" disabled={busy} onClick={()=>finish(action)}>{actions[action]}</button>
          <label><span aria-hidden="true">▾</span><select aria-label="Choose resume action" value={action} disabled={busy} onChange={e=>setAction(e.target.value)}>
            {Object.entries(actions).map(([key,name])=><option key={key} value={key}>{name}</option>)}
          </select></label></div></div></div>
      {application && <div className="resume-job"><Link to={'/applications/'+applicationId} onClick={e=>{if(dirty && !window.confirm('Leave without saving your changes?'))e.preventDefault()}}>{application.position} · {application.company}</Link>
        {/^https?:\/\//i.test(application.source_url || '') && <a href={application.source_url} target="_blank" rel="noreferrer">View job posting ↗</a>}</div>}
      <nav className="resume-jumps" aria-label="Jump to section">{[['layout','Template'],['contact','Header & contact'],...active.map(s=>[s.id,s.label || 'Untitled section'])].map(([key,label])=><button key={key} onClick={()=>jump('resume-'+key)}>{label}</button>)}</nav>
    </header>
    {err && <p role="alert" className="auth-error">{err}</p>}
    <div className="resume-workspace"><fieldset disabled={busy} className="resume-controls">
      <div className="resume-inline" id="resume-layout"><h3>Template · {styles[draft.style]}</h3><button onClick={()=>templates.current.showModal()}>Change template</button></div>
      <dialog ref={templates} className="template-dialog" aria-labelledby="template-title"><div className="resume-inline"><h3 id="template-title">Choose a template</h3><button onClick={()=>templates.current.close()}>Close</button></div>
        <div className="resume-styles">{Object.entries(styles).map(([key,label])=><button key={key} aria-pressed={draft.style===key} onClick={()=>{patch({style:key});templates.current.close()}}><span className={'mini '+key} aria-hidden="true"/>{label}</button>)}</div></dialog>
      {draft.style==='portrait' && <div className="resume-portrait"><label>Optional headshot <input type="file" accept="image/jpeg,image/png,image/webp" onChange={async e=>{const f=e.target.files[0];if(f)try{patch({photo:await portrait(f)})}catch{error('Choose a readable photo.')}}}/></label>
        {draft.photo && <button className="remove-action" onClick={()=>patch({photo:''})}>Remove photo</button>}
        <label><input type="checkbox" checked={draft.bars} onChange={e=>patch({bars:e.target.checked})}/> Show skill proficiency bars</label></div>}
      <details id="resume-contact" className="resume-section"><summary><strong>Header &amp; contact</strong></summary><div className="resume-fields">
        {['name','headline'].map(k=><Field key={k} label={k} value={draft[k]} change={v=>patch({[k]:v})}/>)}
        <label className="resume-field full"><span><input type="checkbox" checked={draft.showContact!==false} onChange={e=>patch({showContact:e.target.checked})}/> Include contact details</span></label>
        <label className="resume-field full"><span><input type="checkbox" checked={draft.contactLabels!==false} onChange={e=>patch({contactLabels:e.target.checked})}/> Label contact details on resume</span></label>
        {Object.entries(draft.contact).map(([k,v])=><Field key={k} label={k} value={v} change={text=>patch({contact:{...draft.contact,[k]:text}})}/>)}</div></details>
      <div className="resume-inline"><h3>Sections</h3><button onClick={()=>{setAdding(!adding);if(!adding)reveal('section-picker')}} aria-expanded={adding}>+ Add section</button></div>
      {adding && <div id="section-picker" className="resume-kind-picker">{Object.entries(kinds).map(([k,label])=><button key={k} onClick={()=>addSection(k)}>{label}</button>)}</div>}
      <small>Use Ctrl+B for bold and Ctrl+I for italic.</small>
      {active.map((s,i)=><SectionEditor key={s.id} initialOpen={opened===s.id} s={s} index={i} total={active.length} profile={profile}
        change={obj=>patch({sections:draft.sections.map(item=>item.id===s.id ? {...s,...obj}:item)})}
        reorder={d=>patch({sections:[...move(active,i,d),...draft.sections.filter(item=>!item.enabled)]})} remove={()=>patch({sections:draft.sections.filter(item=>item.id!==s.id)})}/>)}
    </fieldset><Preview url={url}/></div></main>
}

function ResumeList({api}) {
  const [query,setQuery]=useState('')
  const [rows,setRows]=useState(null), [error,setError]=useState('')
  useEffect(()=>{
    let active=true
    api('/resumes').then(items=>{if(active)setRows(items)}).catch(err=>{if(active)setError(err.message)})
    return ()=>{active=false}
  },[api])
  const [deleting,setDeleting]=useState(null)
  async function remove(row) {
    if(!window.confirm('Delete "'+row.title+'" from Your resumes? Exported PDFs will remain available.'))return
    setDeleting(row.id)
    setError('')
    try {
      await api('/resumes/'+row.id,'DELETE')
      setRows(previous=>previous.filter(item=>item.id!==row.id))
    } catch(err){setError(err.message)}
    finally{setDeleting(null)}
  }
  const matches=rows?.filter(row=>row.title.toLowerCase().includes(query.trim().toLowerCase()))
  return <main className="resume-home"><div className="resume-inline"><h1>Your resumes</h1><Link className="primary-action" to="/resumes/new">Create resume</Link></div>
    <input type="search" className="resume-search" aria-label="Search resumes by name" placeholder="Search resumes by name" value={query} onChange={e=>setQuery(e.target.value)}/>
    {error && <p role="alert">{error}</p>}{!rows ? <p>Loading resumes…</p> : matches.length ?
      <div className="resume-list">{matches.map(row=><article key={row.id}><Link to={'/resumes/'+row.id}>{row.title}</Link><button className="remove-action" disabled={deleting!==null} onClick={()=>remove(row)}>Delete</button></article>)}</div> :
      <p>{rows.length ? 'No matching resumes.' : 'Your saved resumes will appear here.'}</p>}</main>
}

function ResumeLoader({api,resumeId,rawId}) {
  const navigate=useNavigate()
  const [data,setData]=useState(null),[error,setError]=useState('')
  useEffect(()=>{
    let active=true
    async function load(){
      const isNew=resumeId==='new'
      if(isNew && rawId!==null && !/^[1-9]\d*$/.test(rawId))throw new Error('Invalid application link.')
      const [profile,record]=await Promise.all([api('/profile'),isNew ?
        (rawId ? api('/applications/'+rawId) : null) : api('/resumes/'+resumeId+'?context=1')])
      if(!active)return
      const application=isNew ? record : record.application
      if(isNew && application){
        if(application.draft_resume_id){navigate('/resumes/'+application.draft_resume_id,{replace:true});return}
        if(application.status!=='pending' || application.documents.some(doc=>doc.document_type==='resume')){
          navigate('/applications/'+application.id,{replace:true});return
        }
      }
      const initial=isNew ? newDraft(profile) : upgradeCourses(record.draft, profile)
      if(isNew && application){
        initial.title=(application.position+' - '+application.company).slice(0,180)
        const id=uid()
        try {
          await api('/resumes/'+id,'PUT',{draft:initial,revision:0,application_id:application.id})
          if(active)navigate('/resumes/'+id,{replace:true})
        } catch(err) {
          if(err.status!==409)throw err
          const latest=await api('/applications/'+application.id)
          if(active)navigate(latest.draft_resume_id ? '/resumes/'+latest.draft_resume_id : '/applications/'+application.id,{replace:true})
        }
        return
      }
      setData({profile,application,initial,id:isNew ? uid() : resumeId,initialRevision:isNew ? 0 : record.revision,
        canAttach:application?.status==='pending' && (isNew || record.can_attach)})
    }
    load().catch(err=>{if(active)setError(err.message)})
    return ()=>{active=false}
  },[api,resumeId,rawId,navigate])
  if(!data)return <main className="resume-home"><p role={error?'alert':'status'}>{error || 'Opening resume…'}</p></main>
  return <Editor {...data} api={api} onAttached={()=>navigate('/applications/'+data.application.id,{replace:true})}
    onSaved={id=>{if(resumeId==='new')navigate('/resumes/'+id,{replace:true})}}/>
}

export default function ResumePage({token}) {
  const {resumeId}=useParams(),location=useLocation()
  const api=useMemo(()=>authenticatedClient(token),[token])
  const rawId=new URLSearchParams(location.search).get('applicationId')
  return resumeId ? <ResumeLoader key={resumeId+location.search} api={api} resumeId={resumeId} rawId={rawId}/> : <ResumeList api={api}/>
}
