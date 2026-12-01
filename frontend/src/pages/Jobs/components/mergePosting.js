import { listFields } from './listFields.js'

// Capture the form before starting the request, including an unsubmitted list item.
export function mergePosting(current, parsed) {
  const merged = Object.fromEntries(current)
  for (const key of Object.keys(listFields)) {
    merged[key] = current.getAll(key).map(value => value.trim()).filter(Boolean)
  }
  const jobFields = ['company', 'position', 'location', 'description', 'source_url',
    'employment_type', 'salary_min', 'salary_max', ...Object.keys(listFields)]
  for (const key of jobFields) {
    const value = parsed[key]
    if (Array.isArray(value) ? value.length : value != null && String(value).trim() !== '') {
      merged[key] = value
    }
  }
  return merged
}
