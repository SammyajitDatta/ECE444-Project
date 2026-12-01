import { useLocation, useNavigate, useParams } from 'react-router'
import { useEffect, useMemo, useRef, useState } from 'react'
import { authenticatedClient } from '../../api/profile.js'
import { entry, kinds, move, newDraft, reveal, section, styles, uid } from './draft.js'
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

function Editor({initial,id,initialRevision,api,profile,close,updated,applicationId,backToJob}) {
  const [revision,setRevision]=useState(initialRevision)
  const [saved,setSaved]=useState(initialRevision ? initial : null)
  const [draft,setDraft]=useState(initial), [message,status]=useState(''), [err,error]=useState(''), [busy,lock]=useState(false)
  const [preview,setPreview]=useState(true), [adding,setAdding]=useState(false)
  const [opened,setOpened]=useState(null)
  const [pdf,setPdf]=useState(null)
  const [url,setUrl]=useState('')
  const templates=useRef(null)
  const pending=useRef(false), revisionRendered=useRef(false)
  const dirty=draft!==(saved || initial)
  const patch=obj=>{status('');setDraft(d=>({...d,...obj}))}
  useEffect(()=>{
    let active=true
    renderPdf(initial).then(blob=>{if(active && !revisionRendered.current){setPdf(blob);setUrl(URL.createObjectURL(blob))}}).catch(e=>{if(active)error(e.message)})
    return ()=>{active=false}
  },[initial])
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
      const blob = await renderPdf(next, count => { pages = count })
      revisionRendered.current = true
      setDraft(next)
      setPdf(blob)
      setUrl(URL.createObjectURL(blob))
      setAdding(false)
      setPreview(true)
      status('Generated ' + pages + (pages === 1 ? ' page.' : ' pages. Review the length.') + ' Review and save.')
    } catch (e) { error(e.message) }
    finally { pending.current = false; lock(false) }
  }

  async function finish(exporting) {
    if(pending.current)return
    pending.current=true
    lock(true);error('')
    try {
      if(!exporting){
        if(!draft.title.trim())throw new Error('Enter a resume name before saving.')
        const blob=await renderPdf(draft)
        const result=await api('/resumes/'+id,'PUT',{draft,revision})
        revisionRendered.current=true
        setRevision(result.revision);setSaved(draft);setPdf(blob);setUrl(URL.createObjectURL(blob))
        updated({id,title:draft.title,revision:result.revision})
        status('Saved')
        return
      }
      const data=new FormData()
      const filename=saved.title.trim().replace(/[<>:"/\\|?*]/g,'_')+'.pdf'
      data.set('file',pdf,filename);data.set('revision',revision)
      await api('/resumes/'+id+'/export','POST',data)
      const link=document.createElement('a');link.href=url;link.download=filename;link.click()
      status('Exported to Documents')
    }catch(e){error(e.message)}finally{pending.current=false;lock(false)}
  }
  useEffect(()=>{
    function shortcut(e){if((e.ctrlKey || e.metaKey) && e.key.toLowerCase()==='s'){e.preventDefault();if(!e.repeat)finish(false)}}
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
        <button disabled={busy} onClick={()=>{if(!dirty || window.confirm('Discard unsaved changes?'))close()}}>My resumes</button>
        {applicationId && <button disabled={busy} onClick={() => { if (!dirty || window.confirm('Discard unsaved changes?')) backToJob() }}>Back to application</button>}
        <button disabled={busy} title="Replace resume content with selected profile details" onClick={generate}>
          {applicationId ? 'Auto-fill for this job' : 'Auto-fill from profile'}</button>
        <button aria-pressed={preview} onClick={()=>setPreview(!preview)}>{preview?'Hide preview':'Show preview'}</button>
        <button className="primary-action" disabled={busy} onClick={()=>finish(false)} title="Save and refresh preview (Ctrl+S)">Save</button>
        <button disabled={busy || !saved || dirty || !url} title={dirty?'Save changes before exporting':'Download saved PDF'} onClick={()=>finish(true)}>Export PDF</button></div></div>
      <nav className="resume-jumps" aria-label="Jump to section">{[['layout','Template'],['contact','Header & contact'],...active.map(s=>[s.id,s.label || 'Untitled section'])].map(([key,label])=><button key={key} onClick={()=>jump('resume-'+key)}>{label}</button>)}</nav>
    </header>
    {err && <p role="alert" className="auth-error">{err}</p>}
    <div className={'resume-workspace'+(preview?'':' form-only')}><fieldset disabled={busy} className="resume-controls">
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
      <small>Use Ctrl+B for bold and Ctrl+I for italic. Check the bullet lines to include.</small>
      {active.map((s,i)=><SectionEditor key={s.id} initialOpen={opened===s.id} s={s} index={i} total={active.length} profile={profile}
        change={obj=>patch({sections:draft.sections.map(item=>item.id===s.id ? {...s,...obj}:item)})}
        reorder={d=>patch({sections:[...move(active,i,d),...draft.sections.filter(item=>!item.enabled)]})} remove={()=>patch({sections:draft.sections.filter(item=>item.id!==s.id)})}/>)}
    </fieldset>{preview && <Preview url={url}/>}</div></main>
}

function NewEditor(props) {
  const [id] = useState(uid)
  const [initial] = useState(() => newDraft(props.profile))
  return <Editor id={id} initial={initial} initialRevision={0} {...props}/>
}

export default function ResumePage({token}) {
  const {resumeId}=useParams()
  const navigate=useNavigate(), location=useLocation()
  const rawId = new URLSearchParams(location.search).get('applicationId')
  const applicationId = rawId === null ? null : Number(rawId)
  const invalidApplication = rawId !== null && (!/^[0-9]+$/.test(rawId) || !Number.isSafeInteger(applicationId) || applicationId < 1)
  const jobQuery = applicationId ? '?applicationId=' + applicationId : ''
  const api=useMemo(()=>authenticatedClient(token),[token])
  const [profile,setProfile]=useState(null),[rows,setRows]=useState([]),[current,open]=useState(null),[error,setError]=useState('')
  useEffect(()=>{let active=true
    Promise.all([api('/profile'),api('/resumes')]).then(([p,r])=>{if(active){setProfile(p);setRows(r)}}).catch(e=>{if(active)setError(e.message)})
    return ()=>{active=false}
  },[api])
  useEffect(()=>{
    if(!resumeId || resumeId === 'new' || !profile)return
    let active=true
    async function load(){
      try {
        const r=await api('/resumes/'+resumeId)
        if(active)open({id:resumeId,initial:r.draft,initialRevision:r.revision})
      }catch(e){
        if(!active)return
        if(e.status===404 && location.state?.create)open({id:resumeId,initial:newDraft(profile),initialRevision:0})
        else setError(e.message)
      }
    }
    load()
    return ()=>{active=false}
  },[resumeId,api,profile,location.state])
  if (invalidApplication) return <main className="resume-home" role="alert">Invalid application link.</main>
  const editorProps = { api, profile, applicationId, backToJob: () => navigate('/applications/' + applicationId),
    close: () => { open(null); navigate('/resumes' + jobQuery) }, updated: r => {
      setRows(old => [r, ...old.filter(x => x.id !== r.id)])
      if (resumeId === 'new') navigate('/resumes/' + r.id + jobQuery, { replace: true })
    } }
  if (resumeId === 'new') {
    if (!profile) return <main className="resume-home">{error || 'Opening resume.'}</main>
    return <NewEditor key={jobQuery} {...editorProps}/>
  }
  if(resumeId){
    if(current?.id!==resumeId)return <main className="resume-home">{error || 'Opening resume…'}</main>
    return <Editor key={resumeId} {...current} {...editorProps}/>
  }
  return <main className="resume-home"><div className="resume-inline"><h1>Your resumes</h1><button disabled={!profile} className="primary-action" onClick={()=>navigate('/resumes/new' + jobQuery)}>+ Create resume</button></div>
    {error && <p role="alert">{error}</p>}
    {applicationId && <button onClick={editorProps.backToJob}>Back to application</button>}
    {!profile && !error && <p>Loading resumes…</p>}
    {profile && !rows.length && <div className="resume-empty"><h2>Build your first resume</h2><p>Choose a template, then select experience, projects, and skills from your profile.</p></div>}
    <div className="resume-list">{rows.map(r=><button key={r.id} onClick={()=>navigate('/resumes/'+r.id + jobQuery)}><strong>{r.title}</strong><small>Open draft →</small></button>)}</div>
  </main>
}
