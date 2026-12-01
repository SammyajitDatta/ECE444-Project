import { useMemo, useState } from 'react'
import { entry, fieldsFor, line, move, reveal, skillGroups } from './draft.js'

import SkillGroups from './SkillGroups.jsx'

const placeholder = 'Enter data…'

function markdown(event,change) {
  if (!(event.ctrlKey || event.metaKey) || event.altKey) return
  const marker={b:'**',i:'*'}[event.key.toLowerCase()]
  if(!marker)return
  event.preventDefault()
  const el=event.currentTarget, start=el.selectionStart, end=el.selectionEnd
  const value=el.value, selected=value.slice(start,end)
  const wrapped=start>=marker.length && value.slice(start-marker.length,start)===marker && value.slice(end,end+marker.length)===marker
  const offset=wrapped ? -marker.length : marker.length
  change(wrapped ? value.slice(0,start-marker.length)+selected+value.slice(end+marker.length)
    : value.slice(0,start)+marker+selected+marker+value.slice(end))
  requestAnimationFrame(()=>el.setSelectionRange(start+offset,end+offset))
}

export function Field({label,value,change,multiline=false}) {
  const props={value,placeholder,onChange:e=>change(e.target.value),onKeyDown:e=>markdown(e,change)}
  return <label className={'resume-field'+(multiline?' full':'')}><span>{label}</span>
    {multiline?<textarea rows={3} {...props}/>:<input {...props}/>}</label>
}

function Order({index,count,onMove,name}) {
  return <span className="resume-order">{[[-1,'↑','up'],[1,'↓','down']].map(([delta,icon,dir]) =>
    <button type="button" key={dir} aria-label={'Move '+name+' '+dir} title={'Move '+dir} disabled={index+delta<0 || index+delta>=count} onClick={()=>onMove(delta)}>{icon}</button>)}</span>
}

function Lines({lines,onChange,sources}) {
  const [adding,setAdding]=useState('')
  const replace=(id,patch)=>onChange(lines.map(l=>l.id===id ? {...l,...patch} : l))
  function add() {
    if (!adding.trim()) return
    onChange([...lines,...adding.trim().split(/\r?\n/).filter(Boolean).map(v=>line(v))]); setAdding('')
  }
  return <div className="resume-lines"><strong>Bullet lines</strong>
    {lines.map((l,i)=><div className={'resume-line'+(!l.enabled?' omitted':'')} key={l.id}>
      <input type="checkbox" checked={l.enabled} aria-label={'Include line '+(i+1)} onChange={e=>replace(l.id,{enabled:e.target.checked})}/>
      <textarea rows={2} onKeyDown={e=>markdown(e,text=>replace(l.id,{text}))} value={l.text} aria-label={'Line '+(i+1)} placeholder={placeholder} onChange={e=>replace(l.id,{text:e.target.value})}/>
      <Order index={i} count={lines.length} onMove={d=>onChange(move(lines,i,d))} name={'line '+(i+1)}/>
    </div>)}
    <select aria-label="Add bullet from profile" value="" onChange={e=>{
      const text=e.target.value
      const existing=lines.find(l=>l.text===text)
      if(existing)replace(existing.id,{enabled:true})
      else onChange([...lines,line(text)])
    }}><option value="">Add a line from profile…</option>{sources.map(source=><optgroup key={source.id} label={source.name}>
      {source.lines.filter(text=>!lines.some(l=>l.enabled && l.text===text)).map((text,i)=><option key={i} value={text}>{text}</option>)}</optgroup>)}</select>
    <div className="resume-inline"><input aria-label="New bullet" placeholder="Add a bullet and press Enter" value={adding} onChange={e=>setAdding(e.target.value)} onKeyDown={e=>{if(e.key==='Enter') add();else markdown(e,setAdding)}}/><button onClick={add} disabled={!adding.trim()}>Add</button></div>
  </div>
}

export default function SectionEditor({s,index,total,profile,change,reorder,remove,initialOpen}) {
  const [expanded,setExpanded]=useState(initialOpen)
  const [picker,setPicker]=useState(initialOpen && s.kind!=='summary')
  const [search,setSearch]=useState('')
  const items=profile[s.kind] || []
  const sources=useMemo(()=>['experiences','projects','educations','extracurriculars'].flatMap(kind=>
    (profile[kind] || []).map(item=>{
      const e=entry(kind,item)
      return {id:kind+item.id,name:[e.title,e.subtitle].filter(Boolean).join(' · '),lines:e.lines.map(l=>l.text)}
    }).filter(source=>source.lines.length)),[profile])
  const count=s.kind==='skills' ? skillGroups(s).reduce((n,g)=>n+g.skills.length,0) : s.entries.length
  const fields=fieldsFor(s.kind)
  const patchEntry=(id,patch)=>change({entries:s.entries.map(e=>e.id===id ? {...e,...patch} : e)})
  function add(item) {
    const e=entry(s.kind,item)
    change({entries:[...s.entries,e]})
    reveal('entry-'+e.id,'start')
  }
  return <details id={'resume-'+s.id} className="resume-section" open={expanded} onToggle={ev=>{if(ev.target===ev.currentTarget)setExpanded(ev.currentTarget.open)}}>
    <summary><span className="section-position">{index+1}</span><strong>{s.label || 'Untitled section'}</strong><small>{count} {count===1?'entry':'entries'}</small></summary>
    <div className="resume-section-body"><div className="resume-inline"><Order index={index} count={total} onMove={reorder} name={s.label}/>
      <button className="remove-action" onClick={remove}>Remove section</button></div>
      <Field label="Section heading" value={s.label} change={label=>change({label})}/>
      {s.kind==='skills' ? <SkillGroups section={s} profile={profile} change={change}/> : <>
      {s.kind!=='summary' && <div className="resume-inline"><button onClick={()=>setPicker(!picker)} aria-expanded={picker}>Choose from profile</button><button onClick={()=>add({})}>+ Blank entry</button></div>}
      {picker && <div className="resume-picker"><input aria-label={'Search '+s.label} placeholder="Search your profile" value={search} onChange={e=>setSearch(e.target.value)}/>
        {items.length===0 && <small>No matching profile entries. Add a blank entry to start.</small>}
        {items.filter(item=>Object.values(item).join(' ').toLowerCase().includes(search.toLowerCase())).map(item=>{
          const e=entry(s.kind,item), selected=s.entries.some(v=>v.sourceId===item.id)
          return <button key={item.id} disabled={selected} onClick={()=>add(item)}><span>{e.title || e.subtitle || 'Untitled entry'}{s.kind==='experiences' && e.subtitle && <small className="company-caption">{e.subtitle}</small>}</span> <small>{selected?'Added':'+'}</small></button>
        })}</div>}
      {s.entries.map((e,i)=><details key={e.id} id={'entry-'+e.id} className="resume-entry" open={s.kind==='summary' || undefined}>
        <summary>{e.title || e.subtitle || (s.kind==='summary' ? 'Profile summary':'Edit entry')}{s.kind==='experiences' && e.subtitle && <small className="company-caption">{e.subtitle}</small>}</summary>
        {s.kind!=='summary' && <div className="resume-inline"><Order index={i} count={s.entries.length} name={e.title || 'entry'} onMove={d=>change({entries:move(s.entries,i,d)})}/><button className="remove-action" onClick={()=>change({entries:s.entries.filter(v=>v.id!==e.id)})}>Remove entry</button></div>}
        <div className="resume-fields">{Object.entries(fields).map(([k,label])=><Field key={k} label={label} value={e[k]} multiline={k==='body'} change={v=>patchEntry(e.id,{[k]:v})}/>)}</div>

        {!['skills','languages','summary'].includes(s.kind) && <Lines sources={sources} lines={e.lines} onChange={lines=>patchEntry(e.id,{lines})}/>}

      </details>)}</>}
    </div></details>
}

