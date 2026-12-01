import {useState} from 'react'
import {entry, reveal, skillGroups, uid} from './draft.js'

function Group({group, proficiency, available, update, remove}) {
  const [search,setSearch]=useState('')
  const query=search.trim().toLowerCase()
  const matches=available.filter(skill=>skill.name.toLowerCase().includes(query))
  const suggestions=matches.slice(0,12)
  function add(item) {
    const skill=entry('skills',item)
    update({skills:[skill,...group.skills]})
    requestAnimationFrame(()=>{
      const input=document.getElementById('skill-'+skill.id)
      input?.focus({preventScroll:true})
      input?.scrollIntoView({block:'nearest'})
    })
  }
  function edit(id,patch) {
    update({skills:group.skills.map(skill=>skill.id===id ? {...skill,...patch} : skill)})
  }
  return <div className="skill-group" id={'group-'+group.id}>
    <div className="resume-inline"><label>Group name <input value={group.name} placeholder="e.g. Languages" onChange={e=>update({name:e.target.value})}/></label>
      <button className="remove-action" onClick={remove}>Remove group</button></div>
    <div className="skill-rows">{group.skills.map(skill=><div key={skill.id} className="skill-row">
      <input id={'skill-'+skill.id} aria-label="Skill name" placeholder="Enter skill name" value={skill.title} onChange={e=>edit(skill.id,{title:e.target.value})}/>
      {proficiency && <label><input type="number" min="1" max="5" placeholder="–" aria-label={'Proficiency for '+skill.title} value={skill.rating}
        onChange={e=>{const v=e.target.value;if(!v || /^[1-5]$/.test(v))edit(skill.id,{rating:v ? Number(v) : ''})}}/> / 5</label>}
      <button className="remove-action" aria-label={'Remove '+(skill.title || 'skill')} title="Remove skill" onClick={()=>update({skills:group.skills.filter(s=>s.id!==skill.id)})}>🗑</button>
    </div>)}</div>
    <div className="resume-inline"><input aria-label="Search profile skills" placeholder="Find a profile skill" value={search} onChange={e=>setSearch(e.target.value)}/>
      <button onClick={()=>add({})}>+ Blank skill</button></div>
    <div className="skill-options">{suggestions.map(s=><button key={s.id} onClick={()=>add(s)}>+ {s.name}</button>)}</div>
    {matches.length>suggestions.length && <small className="skill-hint">Showing 12 of {matches.length}. Type to narrow the list.</small>}
    {query && !matches.length && <small className="skill-hint">No matching profile skills available.</small>}
  </div>
}

export default function SkillGroups({section,proficiency,profile,change}) {
  const groups=skillGroups(section)
  const used=new Set(groups.flatMap(g=>g.skills.map(skill=>skill.sourceId)))
  const available=profile.skills.filter(skill=>!used.has(skill.id))
  const save=groups=>change({entries:[],groups})
  function addGroup(){
    const id=uid()
    save([...groups,{id,name:'',skills:[]}])
    reveal('group-'+id,'start')
  }
  return <><div className="resume-inline"><strong>Skill groups</strong><button onClick={addGroup}>+ Add group</button></div>
    {groups.map(g=><Group proficiency={proficiency} key={g.id} group={g} available={available}
      update={patch=>save(groups.map(item=>item.id===g.id ? {...g,...patch}:item))}
      remove={()=>save(groups.filter(item=>item.id!==g.id))}/>)}</>
}
