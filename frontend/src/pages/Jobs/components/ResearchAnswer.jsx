import { Fragment } from 'react'

// Render the Markdown used in research summaries as React elements. Source
// offsets refer to the original text, so substitute citations before formatting.
function withSources(result) {
  const chars = Array.from(result.text)
  const sources = []
  let text = ''
  let cursor = 0
  for (const citation of result.citations || []) {
    if (!/^https?:\/\//i.test(citation.url)) continue
    const before = chars.slice(cursor, citation.start).join('')
    const covered = chars.slice(Math.max(cursor, citation.start), citation.end).join('')
    const label = covered.match(/^\(?\[([^\]]+)\]\(https?:\/\/[^\n]+\)\)?$/)?.[1]
    text += before
    if (covered && !label && !/^\[\d+\]$/.test(covered)) text += covered + ' '
    text += '\u0000' + sources.length + '\u0000'
    sources.push({ href: citation.url, label: label || citation.title || citation.url })
    cursor = Math.max(cursor, citation.end)
  }
  return { text: text + chars.slice(cursor).join(''), sources }
}

function inline(text, sources) {
  const tokens = /(\x00(\d+)\x00)|\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)|\*\*(.+?)\*\*|__(.+?)__|\*([^*\n]+)\*|_([^_\n]+)_/g
  const elements = []
  let cursor = 0
  for (const match of text.matchAll(tokens)) {
    elements.push(text.slice(cursor, match.index))
    const [, marker, index, label, href, bold, underlineBold, italic, underlineItalic] = match
    const link = marker ? sources[index] : href && { href, label }
    if (link) elements.push(<a key={match.index} href={link.href} target="_blank" rel="noreferrer">{link.label}</a>)
    else if (bold || underlineBold) elements.push(<strong key={match.index}>{inline(bold || underlineBold, sources)}</strong>)
    else if (italic || underlineItalic) elements.push(<em key={match.index}>{inline(italic || underlineItalic, sources)}</em>)
    cursor = match.index + match[0].length
  }
  return [...elements, text.slice(cursor)]
}

export default function ResearchAnswer({ result }) {
  const { text, sources } = withSources(result)
  const blocks = []
  let current
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim()
    if (!line) { current = null; continue }
    const heading = line.match(/^#{1,6}\s+(.+)/)
    const item = line.match(/^([-*+]|\d+[.)])\s+(.+)/)
    const tag = heading ? 'h3' : item ? (/^\d/.test(item[1]) ? 'ol' : 'ul') : 'p'
    if (current?.tag !== tag || heading) {
      current = { tag, lines: [] }
      blocks.push(current)
    }
    current.lines.push(inline(heading?.[1] || item?.[2] || line, sources))
  }
  return <div className="research-answer markdown">{blocks.map(({tag: Tag, lines}, index) =>
    <Tag key={index}>{lines.map((content, i) => Tag === 'ul' || Tag === 'ol'
      ? <li key={i}>{content}</li>
      : <Fragment key={i}>{i > 0 && ' '}{content}</Fragment>)}</Tag>)}</div>
}
