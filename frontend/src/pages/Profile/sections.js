function section(label, singular, fields) {
  return { label, singular, fields: fields.split(' ') }
}

export const sections = {
  basics: section('Basic information', 'profile', 'first_name last_name email phone headline summary city region country linkedin_url github_url portfolio_url website_url'),
  skills: section('Skills', 'skill', 'name proficiency years_experience notes'),
  experiences: section('Experience', 'experience', 'job_title organization_name experience_type employment_type location work_arrangement start_date end_date is_current description'),
  educations: section('Education', 'education entry', 'institution degree program_name qualification_type field_of_study grade location start_date end_date expected_graduation_date activities description'),
  projects: section('Projects', 'project', 'name role start_date end_date description project_url repository_url'),
  certifications: section('Certifications', 'certification', 'name issuing_organization credential_type credential_id credential_url issue_date expiry_date never_expires description'),
  awards: section('Awards', 'award', 'title issuer award_type date_received description url'),
  publications: section('Publications', 'publication', 'title publication_type authors publisher journal_or_venue published_at doi url abstract description'),
  extracurriculars: section('Extracurriculars', 'activity', 'name organization role activity_type location start_date end_date is_current description url'),
  competitions: section('Competitions', 'competition', 'name organizer competition_type team_name role placement location start_date end_date description url'),
  languages: section('Languages', 'language', 'name proficiency notes'),
  links: section('Additional links', 'link', 'title url link_type position'),
  custom_sections: section('Custom sections', 'custom section', 'title content position'),
}

const labels = {
  linkedin_url: 'LinkedIn URL', github_url: 'GitHub URL', doi: 'DOI', url: 'URL',
  organization_name: 'Company or organization', credential_id: 'Credential ID', is_current: 'Currently active',
  authors: 'Authors (one per line)', never_expires: 'Never expires',
}
export function labelFor(field) {
  return labels[field] || (field[0].toUpperCase() + field.slice(1)).replaceAll('_', ' ').replace(/ url$/, ' URL')
}
export function kind(field) {
  if (['description','activities','summary','notes','abstract','content','authors'].includes(field)) return 'textarea'
  if (['is_current','never_expires'].includes(field)) return 'select'
  if (field.includes('date') || field === 'published_at') return 'date'
  if (['position','years_experience'].includes(field)) return 'number'
  if (field.endsWith('url')) return 'url'
  return {email:'email',phone:'tel'}[field] || 'text'
}
export function displayValue(field, value) {
  if (value == null) return ''
  if (field === 'authors') return value.join('\n')
  if (field === 'content' && typeof value !== 'string') return JSON.stringify(value, null, 2)
  return String(value)
}
export function parseValue(field, text, original) {
  if (field === 'authors') return text.split('\n').map(name => name.trim()).filter(Boolean)
  if (!text.trim()) return field === 'position' ? 0 : null
  if (field === 'content' && original != null && typeof original !== 'string') {
    try { return JSON.parse(text) } catch { throw new Error('Enter valid JSON for this structured content.') }
  }
  if (kind(field) === 'select') return text === 'true'
  if (kind(field) === 'number') return Number(text)
  return text.trim()
}

export function splitLines(text) {
  return text.split(/\r?\n/).map(line => line.trim().replace(/^[-*•]\s+/, '').trim()).filter(Boolean)
}

