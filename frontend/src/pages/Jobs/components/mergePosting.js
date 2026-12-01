import { postingSections } from './applicationFields.js'

export function mergePosting(current, parsed) {
  const merged = Object.fromEntries(current)
  const fields = ['company', 'position', 'location', 'source_url', 'employment_type',
    'salary_min', 'salary_max', 'salary_currency', 'salary_period', ...postingSections.map(([key]) => key)]
  for (const key of fields) {
    const value = parsed[key]
    if (value != null && String(value).trim()) merged[key] = value
  }
  return merged
}
