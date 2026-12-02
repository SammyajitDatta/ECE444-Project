import { Fragment, useState } from 'react'
import { sections, displayValue, parseValue, labelFor, kind, splitLines } from '../sections.js'

import { CoursesEditor, LinesEditor, LinkPicker } from './RelatedFields.jsx'

export default function EntryForm({ section, original, profile, onSave, onCancel }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [related, setRelated] = useState({})
  const [draft, setDraft] = useState('')
  const rows = field => related[field] ?? original?.[field] ?? []
  const update = (field, value) => setRelated(previous => ({ ...previous, [field]: value }))
  const groups = section === 'basics' ? { first_name: 'Personal details', city: 'Location', linkedin_url: 'Professional links' } : {}
  const { fields, singular } = sections[section]
  async function submit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setError('')
    setBusy(true)
    try {
      const changes = { ...related }
      if (draft.trim()) changes.lines = [...rows('lines'), ...splitLines(draft).map(content => ({ content }))]
      for (const field of fields) {
        const value = form.get(field)
        if (value !== displayValue(field, original?.[field])) changes[field] = section === 'skills' && field === 'proficiency' ? (value ? Number(value) : null) : parseValue(field, value, original?.[field])
      }
      await onSave(changes)
    } catch (err) { setError(err.message) }
    finally { setBusy(false) }
  }
  return <form onSubmit={submit}>
    <fieldset disabled={busy} className="editor-fields">
      {fields.map(field => {
        const type = kind(field)
        const required = field === 'email' || (field === 'name' && ['skills','languages'].includes(section)) || (section === 'links' && field === 'url')
        const props = { name: field, defaultValue: displayValue(field, original?.[field]), required }
        return <Fragment key={field}>{groups[field] && <h3 className="field-group">{groups[field]}</h3>}
        <label className={type === 'textarea' ? 'wide' : ''}>
          <span>{labelFor(field)} <small className={required ? 'required-label' : undefined}>{required ? 'Required' : 'Optional'}</small></span>
          {section === 'skills' && field === 'proficiency' ? <select {...props}><option value="">Unrated</option>{[1,2,3,4,5].map(n => <option key={n} value={n}>{n} / 5</option>)}</select> : type === 'textarea' ? <textarea {...props} rows={3} /> :
            type === 'select' ? <select {...props}><option value="">Unspecified</option><option value="true">Yes</option><option value="false">No</option></select> :
            <input {...props} type={type} min={field === 'years_experience' ? 0 : undefined} step={field === 'years_experience' ? 0.1 : undefined} />}
          {field === 'email' && <small>You’ll use this address to sign in.</small>}
        </label></Fragment>
      })}
      {['experiences', 'projects', 'extracurriculars'].includes(section) && <LinesEditor rows={rows('lines')} onChange={value => update('lines', value)} draft={draft} setDraft={setDraft} />}
      {section === 'educations' && <CoursesEditor courses={rows('courses')} onChange={value => update('courses', value)} />}
      {section === 'awards' && <>
        <LinkPicker label="Linked education" options={profile.educations} ids={rows('education_ids')} onChange={value => update('education_ids', value)}
          title={item => [item.institution, item.program_name || item.degree].filter(Boolean).join(' · ') || 'Education #' + item.id} />
        <LinkPicker label="Linked competitions" options={profile.competitions} ids={rows('competition_ids')} onChange={value => update('competition_ids', value)}
          title={item => item.name || 'Competition #' + item.id} />
      </>}
    </fieldset>
    {error && <p className="auth-error" role="alert">{error}</p>}
    <div className="editor-actions"><button className="primary-action" disabled={busy}>{busy ? 'Saving…' : original ? 'Save changes' : 'Add ' + singular}</button>
      {onCancel && <button type="button" disabled={busy} onClick={onCancel}>Cancel</button>}
    </div>
  </form>
}
