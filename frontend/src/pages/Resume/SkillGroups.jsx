import { useRef, useState } from 'react'
import { entry, skillGroups, uid } from './draft.js'

const skillKey = name => (name || '').trim().toLowerCase()

function GroupEditor({ group, proficiency, available, update, remove }) {
  const [search, setSearch] = useState('')
  const [showSuggestions, setShowSuggestions] = useState(false)
  const [selectedId, setSelectedId] = useState(null)
  const searchInput = useRef(null)
  const selected = group.skills.find(skill => skill.id === selectedId)
  const query = skillKey(search)
  const names = new Set(group.skills.map(skill => skillKey(skill.title)))
  const matches = available.filter(skill => !names.has(skillKey(skill.name)) && skillKey(skill.name).includes(query))
  const duplicate = names.has(query)

  function add(item) {
    update({ skills: [entry('skills', item), ...group.skills] })
    setSearch('')
    setSelectedId(null)
    searchInput.current.focus()
  }

  function addByName() {
    if (!query || duplicate) return
    const source = matches.find(skill => skillKey(skill.name) === query)
    add(source || { name: search.trim() })
  }

  function editSkill(patch) {
    update({ skills: group.skills.map(skill => skill.id === selectedId ? { ...skill, ...patch } : skill) })
  }

  return <div className="skill-group-body" id={'skill-editor-' + group.id}>
    <div className="skill-group-settings">
      <label>Group name<input id={'group-name-' + group.id} value={group.name} placeholder="e.g. Languages"
        onChange={event => update({ name: event.target.value })}/></label>
      <button type="button" className="skill-remove" onClick={remove}>Remove group</button>
    </div>
    {group.skills.length > 0 && <div className="skill-tags">{group.skills.map(skill =>
      <button type="button" key={skill.id} id={'skill-tag-' + skill.id} aria-label={'Edit ' + (skill.title || 'unnamed skill')}
        aria-expanded={selectedId === skill.id} onClick={() => setSelectedId(selectedId === skill.id ? null : skill.id)}>
        {skill.title || 'Unnamed skill'}{proficiency && skill.rating > 0 && <small>{skill.rating}/5</small>}
      </button>
    )}</div>}
    {selected && <div className="skill-edit-fields" key={selected.id}>
      <label>Skill name<input autoFocus value={selected.title} onChange={event => editSkill({ title: event.target.value })}/></label>
      {proficiency && <label>Proficiency (1–5)<input type="number" min="1" max="5" value={selected.rating ?? ''}
        onChange={event => {
          const value = event.target.value
          if (!value || /^[1-5]$/.test(value)) editSkill({ rating: value ? Number(value) : '' })
        }}/></label>}
      <button type="button" onClick={() => {
        setSelectedId(null)
        document.getElementById('skill-tag-' + selected.id)?.focus()
      }}>Done</button>
      <button type="button" className="skill-remove" aria-label={'Remove ' + (selected.title || 'skill')} onClick={() => {
        update({ skills: group.skills.filter(skill => skill.id !== selectedId) })
        setSelectedId(null)
        searchInput.current.focus()
      }}>Remove skill</button>
    </div>}
    <div className="skill-add" onBlur={event => {
      if (!event.currentTarget.contains(event.relatedTarget)) setShowSuggestions(false)
    }} onKeyDown={event => {
      if (event.key === 'Escape') setShowSuggestions(false)
    }}>
      <div className="skill-add-field">
        <input ref={searchInput} aria-label="Find or add a skill" placeholder="Find a profile skill or type your own"
          value={search} onFocus={() => setShowSuggestions(true)} onChange={event => {
            setSearch(event.target.value)
            setShowSuggestions(true)
          }} onKeyDown={event => {
            if (event.key === 'Enter' && !event.nativeEvent.isComposing) {
              event.preventDefault()
              addByName()
            }
          }}/>
        <button type="button" disabled={!query || duplicate} onClick={addByName}>Add skill</button>
      </div>
      {showSuggestions && matches.length > 0 && <div className="skill-options" role="group" aria-label="Matching profile skills">
        {matches.slice(0, 6).map(skill =>
          <button type="button" key={skill.id} onClick={() => add(skill)}>+ {skill.name}</button>
        )}
      </div>}
    </div>
  </div>
}

export default function SkillGroups({ section, proficiency, profile, change }) {
  const groups = skillGroups(section)
  const [openId, setOpenId] = useState(() => groups.length === 1 && !groups[0].skills.length ? groups[0].id : null)
  const used = new Set(groups.flatMap(group => group.skills.map(skill => skill.sourceId)))
  const available = profile.skills.filter(skill => !used.has(skill.id))
  const save = next => change({ entries: [], groups: next })

  function addGroup() {
    const id = uid()
    save([...groups, { id, name: '', skills: [] }])
    setOpenId(id)
    requestAnimationFrame(() => document.getElementById('group-name-' + id)?.focus())
  }

  return <>
    <div className="resume-inline"><strong>Skill groups</strong><button type="button" onClick={addGroup}>+ Add group</button></div>
    {groups.length > 0 && <div className="skill-group-list">{groups.map(group => {
      const open = openId === group.id
      const count = group.skills.length
      const preview = group.skills.slice(0, 3).map(skill => skill.title).filter(Boolean).join(', ')
      return <div className="skill-group" key={group.id}>
        <button type="button" className="skill-group-toggle" aria-expanded={open}
          aria-controls={open ? 'skill-editor-' + group.id : undefined} onClick={() => setOpenId(open ? null : group.id)}>
          <strong>{group.name || 'Untitled group'}</strong>
          <span className="skill-group-preview">{!open && preview}{!open && count > 3 && '…'}</span>
          <small>{count} {count === 1 ? 'skill' : 'skills'}</small>
        </button>
        {open && <GroupEditor group={group} proficiency={proficiency} available={available}
          update={patch => save(groups.map(item => item.id === group.id ? { ...item, ...patch } : item))}
          remove={() => {
            save(groups.filter(item => item.id !== group.id))
            setOpenId(null)
          }}/>}
      </div>
    })}</div>}
  </>
}
