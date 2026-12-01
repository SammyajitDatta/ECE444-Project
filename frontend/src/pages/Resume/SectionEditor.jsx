import { useLayoutEffect, useRef, useState } from 'react'
import { entry, fieldsFor, line, move, profileCourses, profileLineTexts, reveal, skillGroups } from './draft.js'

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
  const props={value:value ?? '',placeholder,onChange:e=>change(e.target.value),onKeyDown:e=>markdown(e,change)}
  return <label className={'resume-field'+(multiline?' full':'')}><span>{label}</span>
    {multiline?<textarea rows={3} {...props}/>:<input {...props}/>}</label>
}

function Order({index,count,onMove,name}) {
  return <span className="resume-order">{[[-1,'↑','up'],[1,'↓','down']].map(([delta,icon,dir]) =>
    <button type="button" key={dir} aria-label={'Move '+name+' '+dir} title={'Move '+dir} disabled={index+delta<0 || index+delta>=count} onClick={()=>onMove(delta)}>{icon}</button>)}</span>
}

function Lines({lines,onChange,profileLines}) {
  const [adding,setAdding]=useState('')
  const available=profileLines.filter(text=>!lines.some(l=>l.text===text))
  const replace=(id,patch)=>onChange(lines.map(l=>l.id===id ? {...l,...patch} : l))
  function add() {
    if (!adding.trim()) return
    onChange([...lines,...adding.trim().split(/\r?\n/).filter(Boolean).map(v=>line(v))]); setAdding('')
  }
  return <div className="resume-lines"><strong>Bullet lines</strong>
    {lines.map((l,i)=><div className="resume-line" key={l.id}>
      <button type="button" className="remove-action" aria-label={'Remove bullet '+(i+1)} title="Remove bullet"
        onClick={()=>onChange(lines.filter(item=>item.id!==l.id))}>×</button>
      <textarea rows={2} onKeyDown={e=>markdown(e,text=>replace(l.id,{text}))} value={l.text} aria-label={'Line '+(i+1)} placeholder={placeholder} onChange={e=>replace(l.id,{text:e.target.value})}/>
      <Order index={i} count={lines.length} onMove={d=>onChange(move(lines,i,d))} name={'line '+(i+1)}/>
    </div>)}
    {available.length > 0 && <select aria-label="Add bullet from profile" value="" onChange={e=>{
      const text=e.target.value
      if(text) onChange([...lines,line(text)])
    }}><option value="">Add a line from profile…</option>{available.map((text,i)=><option key={i} value={text}>{text}</option>)}</select>}
    <div className="resume-inline"><input aria-label="New bullet" placeholder="Add a bullet and press Enter" value={adding} onChange={e=>setAdding(e.target.value)} onKeyDown={e=>{if(e.key==='Enter') add();else markdown(e,setAdding)}}/><button onClick={add} disabled={!adding.trim()}>Add</button></div>
  </div>
}

function Courses({selected = [], options, onChange}) {
  const [query, setQuery] = useState('')
  const name = query.trim()
  const key = value => value.trim().toLowerCase()
  const used = new Set(selected.map(key))
  const available = [...new Set(options)].filter(value => !used.has(key(value)) && key(value).includes(key(name)))
  function add(value) {
    if (!value || used.has(key(value))) return
    onChange([...selected, value])
    setQuery('')
  }
  return <div className="resume-lines"><strong>Relevant coursework</strong>
    {selected.length > 0 && <div className="skill-options">{selected.map((value, i) =>
      <button key={i} type="button" aria-label={'Remove course '+value} onClick={()=>onChange(selected.filter((_, j)=>j!==i))}>{value} ×</button>
    )}</div>}
    <div className="resume-inline"><input aria-label="Find or add a course" placeholder="Find a profile course or type a course name"
      value={query} onChange={e=>setQuery(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'){e.preventDefault();add(name)}}}/>
      <button type="button" disabled={!name || used.has(key(name))} onClick={()=>add(name)}>Add course</button></div>
    {available.length > 0 && <select aria-label="Add course from profile" value="" onChange={e=>add(e.target.value)}>
      <option value="">Choose a profile course…</option>{available.map(value=><option key={value}>{value}</option>)}</select>}
  </div>
}

export default function SectionEditor({s,proficiency,index,total,profile,change,reorder,remove,initialOpen}) {
  const [expanded,setExpanded]=useState(initialOpen)
  const [picker,setPicker]=useState(initialOpen && s.kind!=='summary')
  const [search,setSearch]=useState('')
  const grid=useRef(null)
  const [limit,setLimit]=useState(2)
  useLayoutEffect(()=>{
    const element=grid.current
    if(!element)return
    function measure() {
      const tracks=getComputedStyle(element).gridTemplateColumns
      if(tracks && tracks!=='none') setLimit(2 * tracks.trim().split(/\s+/).length)
    }
    measure()
    const observer=new ResizeObserver(measure)
    observer.observe(element)
    return ()=>observer.disconnect()
  },[picker])
  const items=profile[s.kind] || []
  const query=search.trim().toLowerCase()
  const matches=picker ? items.filter(item=>Object.values(item).join(' ').toLowerCase().includes(query)) : []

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
      {s.kind==='skills' ? <SkillGroups proficiency={proficiency} section={s} profile={profile} change={change}/> : <>
      {s.kind!=='summary' && <div className="resume-inline"><button onClick={()=>setPicker(!picker)} aria-expanded={picker}>Choose from profile</button><button onClick={()=>add({})}>+ Blank entry</button></div>}
      {picker && <div className="resume-picker" ref={grid}><input aria-label={'Search '+s.label} placeholder="Search your profile" value={search} onChange={e=>setSearch(e.target.value)}/>
        {!matches.length && <small>{items.length ? 'No matching profile entries.' : 'No profile entries yet. Add a blank entry to start.'}</small>}
        {matches.slice(0,limit).map(item=>{
          const e=entry(s.kind,item), selected=s.entries.some(v=>v.sourceId===item.id)
          return <button key={item.id} disabled={selected} onClick={()=>add(item)}><span>{e.title || e.subtitle || 'Untitled entry'}{s.kind==='experiences' && e.subtitle && <small className="company-caption">{e.subtitle}</small>}</span> <small>{selected?'Added':'+'}</small></button>
        })}
        {matches.length>limit && <small>Showing {limit} of {matches.length}. Type to narrow the list.</small>}
      </div>}
      {s.entries.map((e,i)=><details key={e.id} id={'entry-'+e.id} className="resume-entry" open={s.kind==='summary' || undefined}>
        <summary>{e.title || e.subtitle || (s.kind==='summary' ? 'Profile summary':'Edit entry')}{s.kind==='experiences' && e.subtitle && <small className="company-caption">{e.subtitle}</small>}</summary>
        {s.kind!=='summary' && <div className="resume-inline"><Order index={i} count={s.entries.length} name={e.title || 'entry'} onMove={d=>change({entries:move(s.entries,i,d)})}/><button className="remove-action" onClick={()=>change({entries:s.entries.filter(v=>v.id!==e.id)})}>Remove entry</button></div>}
        <div className="resume-fields">{Object.entries(fields).map(([k,label])=><Field key={k} label={label} value={e[k]} multiline={k==='body'} change={v=>patchEntry(e.id,{[k]:v})}/>)}</div>
        {s.kind==='summary' && profile.summary && <button type="button" onClick={()=>patchEntry(e.id,{body:profile.summary})}>Use profile summary</button>}

        {!['skills','languages','summary'].includes(s.kind) && <Lines profileLines={profileLineTexts(s.kind, items.find(item=>item.id===e.sourceId))} lines={e.lines} onChange={lines=>patchEntry(e.id,{lines})}/>}
        {s.kind==='educations' && <Courses selected={e.courses}
          options={e.sourceId ? profileCourses(items.find(item=>item.id===e.sourceId)) : items.flatMap(profileCourses)}
          onChange={courses=>patchEntry(e.id,{courses})}/>}

      </details>)}</>}
    </div></details>
}

