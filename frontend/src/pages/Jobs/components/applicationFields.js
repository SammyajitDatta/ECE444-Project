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

export function localTime(value) {
  const date = new Date(value)
  return new Date(date.getTime() - date.getTimezoneOffset()*60000).toISOString().slice(0,16)
}
