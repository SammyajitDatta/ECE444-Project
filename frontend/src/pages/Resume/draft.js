import { sections as profileSections } from '../Profile/sections.js'

export const styles = { academic: 'Academic', portrait: 'Portrait', engineering: 'Engineering' }
export const kinds = { summary: 'Summary', ...Object.fromEntries(Object.entries(profileSections)
  .filter(([key]) => key !== 'basics').map(([key, value]) => [key, value.label])) }
export const uid = () => crypto.randomUUID()
const join = (...values) => values.filter(Boolean).join(' · ')
const date = value => value ? new Date(value + 'T12:00:00').toLocaleDateString('en-CA', { month: 'short', year: 'numeric' }) : ''
export const section = kind => ({ id: uid(), kind, label: kinds[kind], enabled: true, entries: [] })
export const line = (text = '') => ({ id: uid(), text, enabled: true })

export function profileLineTexts(kind, item) {
  if (!item) return []
  const lines = (item.lines || []).map(({ content }) => content)
  if (kind === 'educations') {
    if (item.grade) lines.push('GPA: ' + item.grade)
    const courses = (item.courses || []).map(c => c.name || c.code).filter(Boolean)
    if (courses.length) lines.push('Relevant courses: ' + courses.join(', '))
  }
  return lines
}

export function entry(kind, item = {}) {
  const dates = [date(item.start_date || item.issue_date || item.date_received || item.published_at),
    item.is_current ? 'Present' : date(item.end_date || item.expected_graduation_date || item.expiry_date)].filter(Boolean).join(' – ')
  const subtitles = {
    experiences: item.organization_name, educations: join(item.degree, item.program_name || item.field_of_study),
    languages: item.proficiency, certifications: item.issuing_organization, awards: item.issuer,
    projects: item.role, competitions: join(item.organizer, item.placement), extracurriculars: join(item.role, item.organization),
    publications: join(item.authors?.join(', '), item.publisher || item.journal_or_venue),
  }
  return { id: uid(), sourceId: item.id, title: item.job_title || item.institution || item.name || item.title || '',
    subtitle: subtitles[kind] || '', dates, location: item.location || '', url: item.project_url || item.repository_url || item.url || item.credential_url || '',
    body: item.description || item.summary || item.abstract || (typeof item.content === 'string' ? item.content : '') || '',
    rating: kind === 'skills' ? item.proficiency || '' : '', lines: profileLineTexts(kind, item).slice(0, 3).map(text => line(text)) }
}

export function newDraft(p) {
  const summary = section('summary')
  summary.entries.push(entry('summary', { summary: p.summary }))
  return { title: 'My resume', style: 'academic', bars: true, showContact: true, photo: '', name: [p.first_name,p.last_name].filter(Boolean).join(' '),
    headline: p.headline || '', contact: { email: p.email || '', phone: p.phone || '', location: join(p.city,p.region,p.country),
      LinkedIn: p.linkedin_url || '', GitHub: p.github_url || '', portfolio: p.portfolio_url || '', website: p.website_url || '' },
    sections: [summary] }
}

export function fieldsFor(kind) {
  if (kind === 'summary') return { body: 'Summary' }
  if (kind === 'skills') return { title: 'Skill', subtitle: 'Group' }
  if (kind === 'languages') return { title: 'Language', subtitle: 'Fluency' }
  return { title: ({ experiences: 'Role', educations: 'School', projects: 'Project' })[kind] || 'Title',
    subtitle: ({ experiences: 'Company', educations: 'Degree or program', projects: 'Role or technologies' })[kind] || 'Details',
    dates: 'Dates', location: 'Location', url: 'Link', body: 'Description' }
}


export function move(list,i,offset) {
  const next=list.slice()
  next.splice(i+offset,0,next.splice(i,1)[0])
  return next
}


export function skillGroups(section) {
  if (section.groups) return section.groups
  const groups = new Map()
  for (const skill of section.entries) {
    const name = skill.subtitle || ''
    if (!groups.has(name)) groups.set(name, { id: skill.id, name, skills: [] })
    groups.get(name).skills.push(skill)
  }
  return groups.size ? [...groups.values()] : [{ id: section.id, name: '', skills: [] }]
}

export function reveal(id, block='nearest') {
  requestAnimationFrame(() => {
    const el = document.getElementById(id)
    if (!el) return
    if (el.tagName === 'DETAILS') el.open = true
    el.scrollIntoView({block})
  })
}
