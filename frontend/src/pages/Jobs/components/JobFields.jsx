import { useState } from 'react'

import { listFields } from './listFields.js'

function TextList({ name, initial = [] }) {
  const [items, setItems] = useState(initial)
  const [draft, setDraft] = useState('')
  function add(event) {
    if (event.key !== 'Enter' || event.nativeEvent.isComposing) return
    event.preventDefault()
    if (draft.trim()) setItems(previous => [...previous, draft.trim()])
    setDraft('')
  }
  return <div className="wide job-text-list"><label htmlFor={name}>{listFields[name]}</label>
    {items.length > 0 && <ul className="related-tags">{items.map((text,index) =>
      <li key={index}>{text} <button type="button" aria-label={'Remove ' + text} onClick={() => setItems(items.filter((_,i) => i !== index))}>×</button>
        <input type="hidden" name={name} value={text}/></li>)}</ul>}
    <input id={name} name={name} value={draft} onChange={e => setDraft(e.target.value)} onKeyDown={add} placeholder="Type an item and press Enter"/>
  </div>
}

export default function JobFields({ job = {} }) {
  const options = ['Full time','Part time','Contract','Internship','Co-op','Temporary','Volunteer','Other']
  if (job.employment_type && !options.includes(job.employment_type)) options.push(job.employment_type)
  return <>
    <label>Job type<select name="employment_type" defaultValue={job.employment_type || ''}><option value="">Select job type</option>{options.map(value => <option key={value}>{value}</option>)}</select></label>
    {['min','max'].map(bound => <label key={bound}>{bound === 'min' ? 'Minimum salary' : 'Maximum salary'}
      <input type="number" min="0" max="9999999999.99" step=".01" name={'salary_' + bound} defaultValue={job['salary_' + bound] ?? ''}/></label>)}
    <h3 className="field-group">Skills &amp; benefits</h3>
    {Object.keys(listFields).map(name => <TextList key={name} name={name} initial={job[name] || []}/>)}
  </>
}
