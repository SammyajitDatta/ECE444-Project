// The same display text and link targets are used by both export formats.
export function linkTarget(value, kind = '') {
  const text = value?.trim()
  if (!text || /\s/.test(text) && kind !== 'phone') return ''
  if (kind === 'phone' && /^[+()\d .-]+$/.test(text)) return 'tel:' + text.replace(/[^\d+]/g, '')
  if (/^(mailto:|tel:)/i.test(text)) return text
  if (/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(text)) return 'mailto:' + text
  if (/^https?:\/\/[^/\s]+/i.test(text)) return text
  if (/^(?:[\w-]+\.)+[a-z]{2,}(?:[/?#].*)?$/i.test(text)) return 'https://' + text
  return ''
}

export const shortUrl = value => value.trim().replace(/^https?:\/\/(?:www\.)?/i, '').replace(/\/$/, '')

export function contactItems(draft) {
  if (draft.showContact === false) return []
  return Object.entries(draft.contact).filter(([key, value]) =>
    value.trim() && (key.toLowerCase() !== 'location' || draft.showLocation === true)).map(([key, value]) => {
    const kind = key.toLowerCase()
    const label = {github:'GitHub', linkedin:'LinkedIn'}[kind] || key.charAt(0).toUpperCase() + key.slice(1)
    const href = kind === 'location' ? '' : linkTarget(value, kind)
    if (draft.contactLabels !== false && /^https?:/i.test(href)) return [{text:label, bold:true, href}]
    const runs = [{text:href ? shortUrl(value) : value.trim(), href, bold:/^https?:/i.test(href)}]
    if (draft.contactLabels !== false) runs.unshift({text:label + ': ', bold:true})
    return runs
  })
}

export function richText(value = '') {
  const runs = []
  for (const part of value.trim().split(/(\*\*[^*]+\*\*|\*[^*]+\*)/g).filter(Boolean)) {
    const marker = part.match(/^(\*\*|\*)([^*]+)\1$/)
    const style = {bold:marker?.[1] === '**', italic:marker?.[1] === '*'}
    const content = marker ? marker[2] : part
    for (const text of content.split(/((?:https?:\/\/|www\.)[^\s<>]+)/gi).filter(Boolean)) {
      const url = /^(?:https?:\/\/|www\.)/i.test(text) ? text.replace(/[.,;:!?]+$/, '').replace(/\)$/, match => text.includes('(') ? match : '') : ''
      runs.push({...style, text:url || text, href:url && linkTarget(url)})
      if (url && url.length < text.length) runs.push({...style, text:text.slice(url.length)})
    }
  }
  return runs
}

export const resumeBodySize = style => style === 'engineering' ? 12 : 11

export function entryTitle(entry, kind) {
  const runs = richText(entry.title)
  if (['links','awards','certifications','publications','competitions'].includes(kind) && runs.length && linkTarget(entry.url)) {
    return runs.map(run => ({...run, href:linkTarget(entry.url)}))
  }
  for (const url of new Set([entry.url?.trim(),entry.repositoryUrl?.trim()].filter(Boolean))) {
    const href = linkTarget(url)
    if (runs.length) runs.push({text:'  |  '})
    const display = shortUrl(url)
    const label = /^github\.com\//i.test(display) ? 'GitHub' : /^linkedin\.com\//i.test(display) ? 'LinkedIn' : display
    runs.push({text:label, href, bold:true})
  }
  return runs
}

export function educationBullets(entry) {
  const bullets = []
  const grade = entry.gpa?.trim()
  if (grade) bullets.push(richText(/\bGPA\b/i.test(grade) ? grade : grade + ' GPA'))
  const names = (entry.courses || []).filter(name => name.trim())
  if (names.length) bullets.push([{text:'Relevant Courses: ', bold:true}, {text:names.join(', ')}])
  return bullets
}
