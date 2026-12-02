import test from 'node:test'
import assert from 'node:assert/strict'
import { strFromU8, unzipSync } from 'fflate'
import { entry, line, newDraft, section, upgradeCourses } from '../src/pages/Resume/draft.js'
import { renderWord } from '../src/pages/Resume/renderWord.js'

test('upgrading a saved education converts only the selected courses and keeps custom or hidden bullets', () => {
  const profile = { educations: [{ id: 8, courses: [{ name: 'Networks' }, { name: 'Databases' }] }] }
  const education = section('educations')
  const custom = line('Relevant courses: my choice')
  const hidden = { ...line('GPA: 3.0'), enabled: false }
  education.entries = [{ sourceId: 8, lines: [line('Relevant courses: Networks, Databases'), line('GPA: 3.8'), custom, hidden] }]
  const original = { sections: [education] }
  const before = structuredClone(original)
  const converted = upgradeCourses(original, profile)
  const [result] = converted.sections[0].entries
  assert.deepEqual(result.courses, ['Networks', 'Databases'])
  assert.equal(result.gpa, '3.8')
  assert.deepEqual(result.lines, [custom, hidden])
  result.courses = ['Networks']
  assert.deepEqual(upgradeCourses(converted, profile), converted)
  assert.deepEqual(original, before)
})

const photo = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jT1kAAAAASUVORK5CYII='
for (const style of ['academic', 'engineering', 'portrait']) {
  test(style + ' Word export preserves selected content, links and supported profile fields', async () => {
    const draft = { ...newDraft({ first_name: 'A&B', email: 'candidate@example.test' }), style, photo: 'data:image/png;base64,' + photo }
    draft.contact.location = 'Hidden City'
    const project = section('projects')
    project.entries.push(entry('projects', { name: 'Widgets <v2>', repository_url: 'https://example.test/code?a=1&b=2',
      lines: [{ content: 'Reduced **runtime**.' }] }))
    project.entries[0].lines.push({ ...line('Disabled bullet'), enabled: false })
    const skills = section('skills')
    skills.groups = [{ name: 'Tools', skills: [entry('skills', { name: 'C++', proficiency: 4 })] }]
    const omitted = { ...section('projects'), enabled: false, entries: [entry('projects', { name: 'Disabled project' })] }
    draft.sections = [project, skills, omitted]

    const blob = renderWord(draft)
    assert.equal(blob.type, 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
    const parts = unzipSync(new Uint8Array(await blob.arrayBuffer()))
    const body = strFromU8(parts['word/document.xml'])
    const rels = strFromU8(parts['word/_rels/document.xml.rels'])
    assert.match(body, /A&amp;B/)
    assert.match(body, /Widgets &lt;v2&gt;/)
    assert.match(body, /<w:b\/><\/w:rPr><w:t[^>]*>runtime<\/w:t>/)
    assert.doesNotMatch(body, /Disabled bullet|Disabled project|Hidden City/)
    const link = rels.match(/Id="([^"]+)"[^>]+Target="https:\/\/example\.test\/code\?a=1&amp;b=2"/)
    assert.ok(link)
    assert.ok(body.includes('r:id="' + link[1] + '"'))
    assert.equal(body.includes('C++ (4/5)'), style === 'portrait')
    assert.ok(body.includes('C++'))
    if (style === 'portrait') {
      assert.deepEqual(Buffer.from(parts['word/media/headshot.png']), Buffer.from(photo, 'base64'))
      assert.match(body, /r:embed="photo"/)
    } else {
      assert.equal(parts['word/media/headshot.png'], undefined)
    }
  })
}
