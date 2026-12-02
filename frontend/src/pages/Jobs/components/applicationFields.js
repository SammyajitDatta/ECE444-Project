export const statuses = ['pending','applied','screening','interviewing','assessment','offer','accepted','rejected','withdrawn','closed']
const statusLabels = { rejected: 'Employer declined', withdrawn: 'I declined / withdrew' }
export const label = value => statusLabels[value] || value.replaceAll('_', ' ').replace(/^./, char => char.toUpperCase())

export const postingSections = [
  ['description', 'Job description'],
  ['responsibilities', 'Responsibilities'],
  ['requirements_text', 'Requirements'],
  ['preferred_qualifications', 'Preferred qualifications'],
  ['benefits', 'Benefits'],
]

export const applicationFields = [
  ['company','Company','text',220], ['position','Position','text',220], ['status','Status',statuses],
  ['location','Location','text',220], ['source_url','Job posting URL','url'], ['applied_at','Applied on','datetime-local'],
  ['follow_up_at','Follow up','datetime-local'], ...postingSections.map(([key,name])=>[key,name,'textarea']), ['notes','Application notes','textarea'],
]
export function localTime(value) {
  const date = new Date(value)
  return new Date(date.getTime() - date.getTimezoneOffset()*60000).toISOString().slice(0,16)
}

