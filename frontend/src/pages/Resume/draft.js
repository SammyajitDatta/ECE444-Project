import { sections as profileSections } from '../Profile/sections.js'

export const styles = { academic: 'Academic', engineering: 'Engineering', portrait: 'Portrait' }
export const kinds = { summary: 'Summary', ...Object.fromEntries(Object.entries(profileSections)
  .filter(([key]) => key !== 'basics').map(([key, value]) => [key, value.label])) }
export const uid = () => crypto.randomUUID()
const join = (...values) => values.filter(Boolean).join(' · ')
const date = value => value ? new Date(value + 'T12:00:00').toLocaleDateString('en-CA', { month: 'short', year: 'numeric' }) : ''
export const section = kind => ({ id: uid(), kind, label: kinds[kind], enabled: true, entries: [] })
export const line = (text = '') => ({ id: uid(), text, enabled: true })

export function profileCourses(education) {
  return (education?.courses || []).map(course => course.name || course.code).filter(Boolean)
}

// Older drafts stored the profile's course list as a single generated bullet.
// Only convert an exact match so custom wording and hidden bullets survive.
export function upgradeCourses(draft, profile) {
  return {...draft, sections: draft.sections.map(s => s.kind !== 'educations' ? s : {
    ...s, entries: s.entries.map(original => {
      let e = original
      if (e.gpa == null) {
        const old = e.lines.find(l => l.enabled && /^GPA:\s*\S/i.test(l.text))
        if (old) e = {...e, gpa:old.text.replace(/^GPA:\s*/i,''), lines:e.lines.filter(l => l !== old)}
      }
      if (Array.isArray(e.courses)) return e
      const education = profile.educations?.find(item => item.id === e.sourceId)
      const courses = profileCourses(education)
      const oldLine = e.lines.find(l => l.enabled && l.text === 'Relevant courses: ' + courses.join(', '))
      if (oldLine && courses.length) return {...e, courses, lines: e.lines.filter(l => l !== oldLine)}
      const oldNames = new Map((education?.courses || []).filter(c => c.code && c.name).map(c => [join(c.code,c.name), c.name]))
      const matched = e.lines.filter(l => l.enabled && oldNames.has(l.text))
      return matched.length ? {...e, courses:matched.map(l => oldNames.get(l.text)), lines:e.lines.filter(l => !matched.includes(l))} : e
    }),
  })}
}

export function profileLineTexts(kind, item) {
  if (!item) return []
  const lines = (item.lines || []).map(({ content }) => content)
  return lines
}

export function entry(kind, item = {}) {
  const dates = [date(item.start_date || item.issue_date || item.date_received || item.published_at),
    item.is_current ? 'Present' : date(item.end_date || item.expected_graduation_date || item.expiry_date)].filter(Boolean).join(' – ')
  const subtitles = {
    experiences: item.organization_name, educations: join(item.degree, item.program_name || item.field_of_study),
    languages: item.proficiency, certifications: item.issuing_organization, awards: item.issuer,
    projects: item.role, competitions: join(item.placement, item.organizer, item.team_name, item.role), extracurriculars: join(item.role, item.organization),
    publications: join(item.authors?.join(', '), item.publisher || item.journal_or_venue),
  }
  return { id: uid(), sourceId: item.id, title: item.job_title || item.institution || item.name || item.title || '',
    subtitle: subtitles[kind] || '', dates, location: item.location || '', url: item.project_url || item.url || item.credential_url || '',
    body: item.description || item.summary || item.abstract || (typeof item.content === 'string' ? item.content : '') || '',
    rating: kind === 'skills' ? item.proficiency || '' : '', lines: profileLineTexts(kind, item).map(text => line(text)),
    ...(kind === 'educations' ? {courses: [], gpa:item.grade || ''} : {}),
    ...(kind === 'projects' ? {repositoryUrl:item.repository_url || ''} : {}) }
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
    subtitle: ({ experiences: 'Company', educations: 'Degree or program', projects: 'Role or technologies', awards:'Issuer',
      competitions:'Placement, organizer, team or role', certifications:'Issuing organization', publications:'Authors and publication venue',
      extracurriculars:'Role and organization' })[kind] || 'Details',
    ...(kind === 'educations' ? {gpa:'GPA'} : {}),
    dates: 'Dates', location: 'Location', url: 'Link', ...(kind === 'projects' ? {repositoryUrl:'Repository link'} : {}), body: 'Description' }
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
