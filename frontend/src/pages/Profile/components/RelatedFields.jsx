import { useState } from 'react'
import { kind, labelFor, splitLines } from '../sections.js'

export function LinesEditor({ rows, onChange, draft, setDraft, questions = false }) {
  function append() {
    const lines = splitLines(draft)
    const added = (questions ? lines.map(text=>text.replace(/[\s?？]+$/u, '')).filter(Boolean) : lines).map(content=>({content}))
    onChange([...rows, ...added])
    setDraft('')
  }
  return <section className="nested-editor"><h4>{questions ? 'Interview questions' : 'Achievement lines'} <small>Optional</small></h4>
    <ul className={questions ? "question-list" : "bullet-list"}>{rows.map((line, index) => <li key={line.id ? 'saved-' + line.id : 'new-' + index}>
      {questions && <button className="question-remove" type="button" title="Remove question" aria-label={'Remove question: ' + line.content}
        onClick={() => onChange(rows.filter((_, i) => i !== index))}><span aria-hidden="true">×</span></button>}
      <span>{line.content}{questions && '?'}</span>
      {!questions && <button type="button" aria-label={'Remove line ' + (index + 1)} onClick={() => onChange(rows.filter((_, i) => i !== index))}>Remove</button>}
    </li>)}</ul>
    <label>{questions ? 'Add a question' : 'Add a line'}<textarea rows={2} placeholder={questions ? 'Enter an interview question' : 'Describe an accomplishment'} value={draft} onChange={event => setDraft(event.target.value)}
      onKeyDown={event => {
        if (event.key === 'Enter' && !event.nativeEvent.isComposing) { event.preventDefault(); append() }
      }} /></label>
    <div className="nested-footer"><small>Press Enter to add. Paste multiple lines to add them together.</small>
      <button type="button" disabled={!draft.trim()} onClick={append}>{questions ? 'Add question' : 'Add line'}</button></div>
  </section>
}

const courseFields = ['name', 'code', 'description', 'credits', 'grade', 'term', 'year', 'start_date', 'end_date', 'course_url', 'is_relevant']
export function CoursesEditor({ courses, onChange }) {
  const [expanded, setExpanded] = useState(null)
  function update(index, field, value) {
    onChange(courses.map((course, i) => i === index ? { ...course, [field]: value } : course))
  }
  return <section className="nested-editor"><div className="section-heading"><h4>Courses <small>Optional</small></h4>
    <button type="button" onClick={() => { setExpanded(courses.length); onChange([...courses, {}]) }}>+ Add course</button></div>
    {courses.map((course, index) => <div className="course-row" key={course.id ?? 'new-' + index}>
      <div className="section-heading"><button type="button" aria-expanded={expanded === index} onClick={() => setExpanded(expanded === index ? null : index)}>
        {course.code || course.name || 'Course ' + (index + 1)} {expanded === index ? '▴' : '▾'}</button>
        <button type="button" onClick={() => { onChange(courses.filter((_, i) => i !== index)); setExpanded(null) }}>Remove</button></div>
      <div className="course-fields" hidden={expanded !== index}>{courseFields.map(field => {
        const type = ['credits','year'].includes(field) ? 'number' : kind(field)
        const props = { value: course[field] ?? '', onChange: event => update(index, field, event.target.value || null) }
        return <label key={field}><span>{labelFor(field)} <small>Optional</small></span>
          {field === 'is_relevant' ? <select {...props} onChange={e => update(index, field, e.target.value === '' ? null : e.target.value === 'true')}>
            <option value="">Unspecified</option><option value="true">Yes</option><option value="false">No</option></select> :
          type === 'textarea' ? <textarea rows={2} {...props} /> :
          <input type={type} {...props} min={field === 'credits' ? 0 : undefined} step={field === 'credits' ? '.01' : undefined}
            onInvalid={() => setExpanded(index)} />}</label>
      })}</div>
    </div>)}
  </section>
}

export function LinkPicker({ label, options, ids, onChange, title }) {
  return <section className="nested-editor"><label><span>{label} <small>Optional</small></span>
    <select value="" onChange={e => onChange([...ids, Number(e.target.value)])}>
      <option value="">{options.length ? 'Select an entry to link' : 'No entries available'}</option>
      {options.filter(item => !ids.includes(item.id)).map(item => <option key={item.id} value={item.id}>{title(item)}</option>)}
    </select></label>
    <ul className="linked-list">{options.filter(item => ids.includes(item.id)).map(item =>
      <li key={item.id}>{title(item)} <button type="button" aria-label={'Unlink ' + title(item)} onClick={() => onChange(ids.filter(id => id !== item.id))}>Unlink</button></li>)}</ul>
  </section>
}
