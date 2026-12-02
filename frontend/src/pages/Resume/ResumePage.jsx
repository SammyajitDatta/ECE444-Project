import { Link, useLocation, useNavigate, useParams } from 'react-router'
import { useEffect, useMemo, useRef, useState } from 'react'
import { loadHeadshot } from '../../api/headshot.js'
import { authenticatedClient } from '../../api/profile.js'
import { entry, kinds, move, newDraft, reveal, section, styles, uid, upgradeCourses } from './draft.js'
import { renderWord } from './renderWord.js'
import { renderPdf } from './renderPdf.js'
import { fitGeneratedResume, generationBudget } from './fitGeneratedResume.js'
import SectionEditor, { Field } from './SectionEditor.jsx'
import './resume.css'

function withProfilePhoto(draft, profile, image) {
  const visible = draft.style==='portrait' && draft.includeHeadshot!==false && image
  return {...draft,photo:visible ? image : '',headshotKey:visible ? profile.headshot_key : null}
}

function Preview({url}) {
  const [zoom,setZoom]=useState('page')
  const fragment=zoom==='page' ? 'view=Fit' : zoom==='fit' ? 'view=FitH' : 'zoom='+zoom
  return <aside className="resume-proof"><div className="resume-inline"><h3>Preview</h3>
    <label>Zoom <select value={zoom} onChange={e=>setZoom(e.target.value)}>
      <option value="page">Fit page</option><option value="fit">Fit width</option>{[40,50,65,75,85,100,125,150].map(n=><option key={n} value={n}>{n}%</option>)}</select></label></div>
    {url && <iframe key={zoom} title="Resume preview" src={url+'#toolbar=0&navpanes=0&'+fragment}/>}</aside>
}

function Editor({initial,id,initialRevision,api,profile,profilePhoto,photoError,application,canAttach,onSaved,onAttached}) {
  const applicationId=application?.id
  const [revision,setRevision]=useState(initialRevision)
  const [saved,setSaved]=useState(initialRevision ? initial : null)
  const [draft,setDraft]=useState(initial), [message,status]=useState(''), [err,error]=useState(''), [busy,lock]=useState(false)
  const [adding,setAdding]=useState(false)
  const [opened,setOpened]=useState(null)
  const [action,setAction]=useState(canAttach ? 'attach' : 'export')
  const actions={...(canAttach ? {attach:'Finish & attach'} : {}),download:'Download PDF',word:'Download Word (.docx)',export:'Export to Documents'}
  const [proof,setProof]=useState({draft:initial})
  const [url,setUrl]=useState('')
  const templates=useRef(null)
  const pending=useRef(false)
  const dirty=draft!==(saved || initial)
  const patch=obj=>{status('');setDraft(d=>({...d,...obj}))}
  useEffect(()=>{
    let active=true
    Promise.resolve(proof.pdf || renderPdf(proof.draft)).then(blob=>{
      if(active)setUrl(URL.createObjectURL(blob))
    }).catch(err=>{if(active)error(err.message)})
    return ()=>{active=false}
  },[proof])
  useEffect(()=>()=>{if(url)URL.revokeObjectURL(url)},[url])
  async function generate() {
    if (pending.current) return
    pending.current = true
    lock(true)
    error('')
    try {
      const budget = await generationBudget(draft,profile)
      const { draft: generated, priorities } = await api('/ai/resume', 'POST', {
        application_id: applicationId, style: draft.style, budget,
      })
      const result = await fitGeneratedResume({...draft,generatedFor:draft.style,sections:generated.sections},priorities,budget,profile)
      setDraft(result.draft)
      setProof(result)
      setAdding(false)
      status('Generated one page. Review and save.')
    } catch (e) { error(e.message) }
    finally { pending.current = false; lock(false) }
  }

  async function finish(action='save', snapshot=draft) {
    if(pending.current)return
    pending.current=true
    lock(true);error('')
    try {
      if(!snapshot.title.trim())throw new Error('Enter a resume name before saving.')
      if(action==='download' || action==='word'){
        const word=action==='word'
        const blob=word ? renderWord(snapshot) : await renderPdf(snapshot)
        const link=document.createElement('a')
        link.href=URL.createObjectURL(blob)
        link.download=snapshot.title.trim().replace(/[<>:"/\\|?*]/g,'_')+(word ? '.docx' : '.pdf')
        link.click()
        setTimeout(()=>URL.revokeObjectURL(link.href),1000)
        status((word ? 'Word document' : 'PDF') + ' downloaded' + (dirty ? ' · Unsaved changes' : ''))
        return
      }
      // A new layout also needs a fresh PDF when the stored draft content is identical.
      const result=await api('/resumes/'+id,'PUT',{draft:{...snapshot,photo:'',layoutVersion:5},revision,application_id:applicationId || null})
      setRevision(result.revision);setSaved(snapshot);setProof(previous=>previous.draft===snapshot ? previous : {draft:snapshot})
      if(action!=='save'){
        const blob=await renderPdf(snapshot)
        const data=new FormData()
        data.set('file',blob,snapshot.title.trim().replace(/[<>:"/\\|?*]/g,'_')+'.pdf')
        data.set('revision',result.revision)
        if(action==='attach')data.set('application_id',applicationId)
        await api('/resumes/'+id+'/export','POST',data)
        if(action==='attach'){onAttached();return}
      }
      status(action==='export' ? 'PDF saved to Documents' : 'Saved')
      onSaved(id)
    }catch(e){error(e.message)}finally{pending.current=false;lock(false)}
  }
  function switchTemplate(style) {
    templates.current.close()
    if (style === draft.style || pending.current) return
    const next = withProfilePhoto({...draft, style, generatedFor:draft.generatedFor || (draft.sections.length ? 'unverified' : null)},profile,profilePhoto)
    setDraft(next)
    setProof({draft:next})
    finish('save', next)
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
    if(kind==='summary')s.entries.push(entry(kind))
    reveal('resume-'+s.id,'start');setOpened(s.id);patch({sections:[...draft.sections,s]});setAdding(false)
  }
  const active=draft.sections.filter(s=>s.enabled)
  return <main className="resume-editor">
    <div className="resume-workspace"><header className="resume-toolbar"><div className="resume-bar">
      <label className="resume-name-field"><small>Resume builder</small>
        <textarea aria-label="Resume name" rows={1} maxLength={180} value={draft.title} disabled={busy}
          onChange={e=>patch({title:e.target.value.replace(/[\r\n]+/g,' ')})}
          onKeyDown={e=>{if(e.key==='Enter' && !e.nativeEvent.isComposing)e.preventDefault()}}/>
      </label>
      <div className="resume-inline"><small role="status">{busy?'Working…':message || (dirty?'Unsaved changes':saved?'Saved':'New draft')}</small>
        <button disabled={busy} title="Replace resume content with selected profile details" onClick={generate}>
          {draft.sections.length ? 'Regenerate · replace content' : applicationId ? 'Generate for this job' : 'Generate from profile'}</button>
        <button className={canAttach ? undefined : "primary-action"} disabled={busy} onClick={()=>finish()} title="Save draft (Ctrl+S)">Save</button>
        <div className="resume-action"><button className="primary-action" disabled={busy} onClick={()=>finish(action)}>{actions[action]}</button>
          <label><span aria-hidden="true">▾</span><select aria-label="Choose resume action" value={action} disabled={busy} onChange={e=>setAction(e.target.value)}>
            {Object.entries(actions).map(([key,name])=><option key={key} value={key}>{name}</option>)}
          </select></label></div></div></div>
      {application && <nav className="resume-job" aria-label="Application links">
        <Link to={'/applications/'+applicationId} onClick={e=>{if(dirty && !window.confirm('Leave without saving your changes?'))e.preventDefault()}}>
          <span aria-hidden="true">←</span> Return to Application</Link>
        {/^https?:\/\//i.test(application.source_url || '') && <a href={application.source_url} target="_blank" rel="noreferrer">
          Go to Job Posting <span aria-hidden="true">↗</span></a>}
      </nav>}
      <nav className="resume-jumps" aria-label="Jump to section">{[['layout','Template'],['contact','Header & contact'],...active.map(s=>[s.id,s.label || 'Untitled section'])].map(([key,label])=><button key={key} onClick={()=>jump('resume-'+key)}>{label}</button>)}</nav>
      {err && <p role="alert" className="auth-error">{err}</p>}
    </header>
    <fieldset disabled={busy} className="resume-controls">
      <div className="resume-inline" id="resume-layout"><h3>Template · {styles[draft.style]}</h3><button onClick={()=>templates.current.showModal()}>Change template</button></div>
      {draft.generatedFor && draft.generatedFor!==draft.style && <small role="status">
        {draft.generatedFor==='unverified' ? 'Page fit has not been checked for this template.' : 'Generated for '+styles[draft.generatedFor]+'.'}
        {' '}Regenerate to fit the content to {styles[draft.style]}.</small>}
      <dialog ref={templates} className="template-dialog" aria-labelledby="template-title"><div className="resume-inline"><h3 id="template-title">Choose a template</h3><button onClick={()=>templates.current.close()}>Close</button></div>
        <p>Switching templates saves your edits and updates the preview. To select content that fits the new template on one page, choose Regenerate.</p>
        <div className="resume-styles">{Object.entries(styles).map(([key,label])=><button key={key} aria-pressed={draft.style===key} onClick={()=>switchTemplate(key)}><span className={'mini '+key} aria-hidden="true"/>{label}</button>)}</div></dialog>
      {draft.style==='portrait' && <div className="resume-portrait">{profilePhoto ? <label><input type="checkbox" checked={draft.includeHeadshot!==false} onChange={e=>{
          const next=withProfilePhoto({...draft,includeHeadshot:e.target.checked},profile,profilePhoto)
          setDraft(next);setProof({draft:next});status('')
        }}/> Include profile headshot</label> : <small>{photoError || 'Add a professional headshot in your profile to include it here.'}</small>}
        <label><input type="checkbox" checked={draft.bars} onChange={e=>patch({bars:e.target.checked})}/> Show skill proficiency bars</label></div>}
      <details id="resume-contact" className="resume-section"><summary><strong>Header &amp; contact</strong></summary><div className="resume-fields">
        {['name','headline'].map(k=><Field key={k} label={k} value={draft[k]} change={v=>patch({[k]:v})}/>)}
        <label className="resume-field full"><span><input type="checkbox" checked={draft.showContact!==false} onChange={e=>patch({showContact:e.target.checked})}/> Include contact details</span></label>
        <label className="resume-field full"><span><input type="checkbox" checked={draft.contactLabels!==false} onChange={e=>patch({contactLabels:e.target.checked})}/> Label contact details on resume</span></label>
        <label className="resume-field full"><span><input type="checkbox" checked={draft.showLocation===true} onChange={e=>patch({
          showLocation:e.target.checked, contact:{...draft.contact,location:draft.contact.location || [profile.city,profile.region,profile.country].filter(Boolean).join(', ')}
        })}/> Include location in header</span></label>
        {Object.entries(draft.contact).filter(([k])=>k.toLowerCase()!=='location' || draft.showLocation===true).map(([k,v])=><Field key={k} label={k} value={v} change={text=>patch({contact:{...draft.contact,[k]:text}})}/>)}</div></details>
      <div className="resume-inline"><h3>Sections</h3><button onClick={()=>{setAdding(!adding);if(!adding)reveal('section-picker')}} aria-expanded={adding}>+ Add section</button></div>
      {adding && <div id="section-picker" className="resume-kind-picker">{Object.entries(kinds).map(([k,label])=><button key={k} onClick={()=>addSection(k)}>{label}</button>)}</div>}
      <small>Use Ctrl+B for bold and Ctrl+I for italic.</small>
      {active.map((s,i)=><SectionEditor key={s.id} initialOpen={opened===s.id} s={s} proficiency={draft.style==='portrait' && draft.bars} index={i} total={active.length} profile={profile}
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
      let profilePhoto = '', photoError = ''
      try {
        profilePhoto = await loadHeadshot(api,'/profile/headshot',profile.headshot_key)
      } catch {
        photoError = 'Your profile headshot could not be loaded. Reopen the builder to retry.'
      }
      if(!active)return
      setData({profile,profilePhoto,photoError,application,initial:withProfilePhoto(initial,profile,profilePhoto),id:isNew ? uid() : resumeId,initialRevision:isNew ? 0 : record.revision,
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
