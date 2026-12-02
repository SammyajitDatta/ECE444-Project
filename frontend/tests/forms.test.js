import test from 'node:test'
import assert from 'node:assert/strict'
import { act, createElement, useState } from 'react'
import domino from 'domino'
import AiDocumentImport from '../src/components/AiDocumentImport.jsx'
import Outreach from '../src/pages/Jobs/components/Outreach.jsx'
import CompanyResearch from '../src/pages/Jobs/components/CompanyResearch.jsx'
import { sortedInterviews } from '../src/pages/Jobs/Interviews.jsx'
import { mergePosting } from '../src/pages/Jobs/components/mergePosting.js'
import { displayValue, parseValue, splitLines } from '../src/pages/Profile/sections.js'
import SkillGroups from '../src/pages/Resume/SkillGroups.jsx'

async function mount(t, Component, props) {
  const window = domino.createWindow('<html><body><main></main></body></html>')
  for (const [name, value] of Object.entries({ window, document: window.document, IS_REACT_ACT_ENVIRONMENT: true })) {
    const old = Object.getOwnPropertyDescriptor(globalThis, name)
    Object.defineProperty(globalThis, name, { configurable: true, value })
    t.after(() => {
      if (old) Object.defineProperty(globalThis, name, old)
      else delete globalThis[name]
    })
  }
  const { createRoot } = await import('react-dom/client')
  const container = window.document.querySelector('main')
  const root = createRoot(container)
  await act(() => root.render(createElement(Component, props)))
  return {
    find: selector => container.querySelector(selector),
    window,
    async fire(element, type) {
      const event = window.document.createEvent('Event')
      event.initEvent(type, true, true)
      await act(async () => { element.dispatchEvent(event) })
    },
    unmount: () => act(() => root.unmount()),
  }
}

test('profile replacement needs confirmation and a cancelled import can still be submitted', async t => {
  const imported = t.mock.fn()
  const busy = t.mock.fn()
  const ui = await mount(t, AiDocumentImport, { action: 'Fill profile', allowProfileReplacement: true, importFile: imported, onBusy: busy })
  try {
    const file = new File(['Fixture resume'], 'master.txt')
    assert.ok(ui.find('button').disabled)
    Object.defineProperty(ui.find('[type=file]'), 'files', { value: [file] })
    await ui.fire(ui.find('[type=file]'), 'change')
    assert.equal(ui.find('button').disabled, false)
    const checkbox = ui.find('[type=checkbox]')
    Object.getOwnPropertyDescriptor(ui.window.HTMLInputElement.prototype, 'checked').set.call(checkbox, true)
    await ui.fire(checkbox, 'click')
    const confirm = t.mock.fn(() => false)
    ui.window.confirm = confirm
    const form = ui.find('form')
    form.reset = t.mock.fn()
    await ui.fire(form, 'submit')
    assert.equal(imported.mock.callCount(), 0)
    assert.equal(busy.mock.callCount(), 0)
    const warning = confirm.mock.calls[0].arguments[0]
    assert.match(warning, /basic information.+updated wherever the resume provides a value/i)
    assert.match(warning, /sign-in email and headshot will be kept/i)
    assert.match(warning, /entries missing from the resume will be removed/i)
    confirm.mock.mockImplementation(() => true)
    await ui.fire(form, 'submit')
    const [payload] = imported.mock.calls[0].arguments
    assert.equal(payload.get('file').name, 'master.txt')
    assert.equal(payload.get('mode'), 'replace')
    assert.deepEqual(busy.mock.calls.map(call => call.arguments[0]), [true, false])
    assert.ok(ui.find('button').disabled)
    assert.equal(checkbox.checked, false)
  } finally { await ui.unmount() }
})

test('outreach explains contact eligibility and supports a custom coffee chat recipient', async t => {
  const api = t.mock.fn(async () => ({ recipient: 'Sam', subject: 'Coffee?', body: 'Hello Sam', revision: 1 }))
  const row = { id: 9, company: 'Example', position: 'Engineer',
    outreach: { job_outreach: { recipient: 'Ari', subject: 'Application', body: 'Hello Ari', revision: 1 } },
    contacts: { result: {
      hiring: [{ id: 'hr', name: 'Ari', title: 'Recruiter' }],
      general: [{ id: 'eng', name: 'Lee', title: 'Engineer' }],
      status: { hiring: 'timed_out', general: 'found' },
    } } }
  const ui = await mount(t, Outreach, { api, row })
  try {
    const jobOutreach = ui.find('[value=job_outreach]')
    const coffeeChat = ui.find('[value=coffee_chat]')
    assert.ok(jobOutreach.checked)
    assert.match(jobOutreach.parentNode.textContent, /HR and recruiting contacts only/)
    assert.match(coffeeChat.parentNode.textContent, /everyone at the company/)
    const jobRecipients = ui.find('.outreach-card:not([hidden]) select')
    assert.deepEqual(Array.from(jobRecipients.options, option => option.value), ['custom', 'hr'])
    assert.match(ui.find('[role=tabpanel]').textContent, /30 seconds/)
    assert.equal(Array.from(ui.find('[role=tablist]').parentNode.querySelectorAll('button'))
      .some(button => button.textContent === 'Search the web'), false)
    await ui.fire(ui.find('#contact-tab-general'), 'click')
    assert.match(ui.find('[role=tabpanel]:not([hidden])').textContent, /Coffee chats only/)
    Object.getOwnPropertyDescriptor(ui.window.HTMLInputElement.prototype, 'checked').set.call(coffeeChat, true)
    await ui.fire(coffeeChat, 'click')
    const card = ui.find('.outreach-card:not([hidden])')
    assert.equal(card.querySelector('h2').textContent, 'Coffee chat')
    assert.deepEqual(Array.from(card.querySelector('select').options, option => option.value), ['custom', 'hr', 'eng'])
    const name = card.querySelector('input')
    // Use the native setter to simulate typing past React's value tracker.
    Object.getOwnPropertyDescriptor(ui.window.HTMLInputElement.prototype, 'value').set.call(name, ' Sam ')
    await ui.fire(name, 'input')
    assert.equal(card.querySelector('form button').disabled, false)
    await ui.fire(card.querySelector('form'), 'submit')
    assert.deepEqual(api.mock.calls.map(call => call.arguments), [
      ['/applications/9/outreach/coffee_chat/template', 'POST', { recipient: 'Sam' }],
    ])
    assert.match(card.textContent, /Hello Sam/)
  } finally { await ui.unmount() }
})

test('refresh greeting appears for a new recipient and saves the change once', async t => {
  const draft = { recipient: 'Ari', subject: 'Coffee?', body: 'Hi Ari,\n\nFree this week?', revision: 'v1' }
  const api = t.mock.fn(async () => ({ ...draft, recipient: 'Lee', body: 'Hi Lee,\n\nFree this week?', revision: 'v2' }))
  const row = { id: 9, outreach: { coffee_chat: draft }, contacts: { result: {
    hiring: [], general: [{ id: 'lee', name: 'Lee', title: 'Engineer' }],
  } } }
  const ui = await mount(t, Outreach, { api, row })
  try {
    const card = ui.find('.outreach-card:not([hidden])')
    const form = card.querySelector('form')
    assert.ok(!form.querySelector('button'))
    await ui.fire(form, 'submit')
    assert.equal(api.mock.callCount(), 0)

    const select = form.querySelector('select')
    select.value = 'lee'
    await ui.fire(select, 'change')
    assert.equal(form.querySelector('button').textContent, 'Refresh greeting')
    assert.equal(form.querySelector('button').disabled, false)
    await ui.fire(form, 'submit')
    assert.deepEqual(api.mock.calls.map(call => call.arguments), [
      ['/applications/9/outreach/coffee_chat/recipient', 'PATCH', { contact_id: 'lee', revision: 'v1' }],
    ])
    assert.equal(card.querySelector('.research-answer').textContent, 'Hi Lee,\n\nFree this week?')
    assert.ok(!form.querySelector('button'))
  } finally { await ui.unmount() }
})

test('contact links label a matching source once and keep distinct source pages', async t => {
  const linkedin = 'https://www.linkedin.com/in/lee/'
  const website = 'https://example.test/team?id=1'
  const directory = 'https://example.test/team?id=2'
  const people = [
    { linkedin, website, source_url: 'https://linkedin.com/in/lee?trk=public', email_source_url: website },
    { linkedin, website, source_url: website, email_source_url: website },
    { linkedin, website, source_url: directory },
  ].map((person, i) => ({ ...person, id: String(i), name: 'Contact ' + i, title: 'Recruiter' }))
  const row = { id: 9, contacts: { result: { hiring: people, general: [] } } }
  const ui = await mount(t, Outreach, { row })
  try {
    const rows = ui.find('#contact-panel-hiring').querySelectorAll('.contact-links')
    const links = Array.from(rows, group => Array.from(group.querySelectorAll('a'),
      link => [link.textContent, link.getAttribute('href')]))
    assert.deepEqual(links, [
      [['LinkedIn (source)', people[0].source_url], ['Professional website (email source)', website]],
      [['LinkedIn', linkedin], ['Professional website (source)', website]],
      [['LinkedIn', linkedin], ['Professional website', website], ['Source', directory]],
    ])
  } finally { await ui.unmount() }
})

test('a failed profile import keeps the file for retry and defaults to merging', async t => {
  const imported = t.mock.fn()
  imported.mock.mockImplementationOnce(async () => { throw new Error('Unreadable resume') })
  const ui = await mount(t, AiDocumentImport, { action: 'Fill profile', allowProfileReplacement: true, importFile: imported })
  try {
    const file = new File(['Fixture resume'], 'resume.txt')
    Object.defineProperty(ui.find('[type=file]'), 'files', { value: [file] })
    const form = ui.find('form')
    form.reset = t.mock.fn()
    await ui.fire(ui.find('[type=file]'), 'change')
    await ui.fire(form, 'submit')
    assert.equal(ui.find('[role=alert]').textContent, 'Unreadable resume')
    assert.equal(ui.find('button').disabled, false)
    assert.equal(form.reset.mock.callCount(), 0)
    await ui.fire(form, 'submit')
    assert.equal(imported.mock.callCount(), 2)
    for (const call of imported.mock.calls) {
      const [payload] = call.arguments
      assert.equal(payload.get('file'), file)
      assert.equal(payload.has('mode'), false)
    }
    assert.equal(form.reset.mock.callCount(), 1)
    assert.ok(!ui.find('[role=alert]'))
  } finally { await ui.unmount() }
})

test('skill groups open one at a time and retain profile and custom skills in older drafts', async t => {
  const profile = { skills: [{ id: 15, name: 'Python', proficiency: 4 }] }
  let saved
  function Skills() {
    const [section, setSection] = useState({ id: 'section', entries: [
      { id: 'cpp', title: 'C++', subtitle: 'Languages', rating: 5 },
      { id: 'linux', title: 'Linux', subtitle: 'Systems' },
    ] })
    return createElement(SkillGroups, { section, profile, proficiency: true, change: patch => {
      saved = { ...section, ...patch }
      setSection(saved)
    } })
  }
  const ui = await mount(t, Skills)
  try {
    const groups = ui.window.document.querySelectorAll('.skill-group-toggle')
    assert.equal(groups.length, 2)
    assert.ok(!ui.find('.skill-group-body'))
    await ui.fire(groups[0], 'click')
    await ui.fire(ui.find('[aria-label="Edit C++"]'), 'click')
    assert.equal(ui.find('input[type=number]').value, '5')
    await ui.fire(groups[1], 'click')
    assert.ok(!ui.find('input[type=number]'))
    assert.equal(ui.window.document.querySelectorAll('.skill-group-body').length, 1)
    const search = ui.find('[aria-label="Find or add a skill"]')
    async function type(value) {
      Object.getOwnPropertyDescriptor(ui.window.HTMLInputElement.prototype, 'value').set.call(search, value)
      await ui.fire(search, 'input')
    }
    await type('py')
    await ui.fire(ui.find('[aria-label="Matching profile skills"] button'), 'click')
    assert.deepEqual(saved.entries, [])
    assert.equal(saved.groups[0].skills[0].title, 'C++')
    assert.equal(saved.groups[1].skills[0].sourceId, 15)
    assert.equal(saved.groups[1].skills[0].rating, 4)
    await type('Hardware bring-up')
    await ui.fire(ui.find('.skill-add-field button'), 'click')
    assert.equal(saved.groups[1].skills[0].title, 'Hardware bring-up')
    await ui.fire(ui.find('[aria-label="Edit Hardware bring-up"]'), 'click')
    await ui.fire(ui.find('[aria-label="Remove Hardware bring-up"]'), 'click')
    assert.deepEqual(saved.groups[1].skills.map(skill => skill.title), ['Python', 'Linux'])
  } finally { await ui.unmount() }
})

test('posting import preserves manual fields and accepts a zero salary bound', () => {
  const form = new FormData()
  for (const [key, value] of Object.entries({ position: 'Draft', company: 'Example', location: 'Toronto', status: 'pending', notes: 'Call Alex' })) form.set(key, value)
  const result = mergePosting(form, { company: null, position: 'Engineer', location: '  ', salary_min: 0, status: 'applied', notes: 'overwrite' })
  assert.deepEqual(result, { company: 'Example', position: 'Engineer', location: 'Toronto', status: 'pending', notes: 'Call Alex', salary_min: 0 })
})

test('a research conflict reloads the saved answer and links its citation without repeating the search', async t => {
  const result = { text: '🌎 Builds sensors. [1]', citations: [
    { start: 18, end: 21, title: 'Company report', url: 'https://example.test/report' },
  ] }
  const api = t.mock.fn(async (path, method) => {
    if (method === 'POST') throw Object.assign(new Error('Already researched'), { status: 409 })
    return { research: { company: { result } } }
  })
  const ui = await mount(t, CompanyResearch, { api, row: { id: 8, company: 'Lab', position: 'Engineer' } })
  try {
    const panel = ui.find('[aria-label="Company overview"]')
    await ui.fire(panel.querySelector('button'), 'click')
    assert.deepEqual(api.mock.calls.map(call => call.arguments), [
      ['/applications/8/research/company', 'POST', { company: 'Lab', position: 'Engineer' }], ['/applications/8'],
    ])
    assert.ok(panel.querySelector('button').disabled)
    assert.equal(panel.querySelector('a').getAttribute('href'), 'https://example.test/report')
    assert.equal(panel.querySelector('.research-answer').textContent, '🌎 Builds sensors. Company report')
  } finally { await ui.unmount() }
})

test('profile fields round trip authors and structured content and normalize pasted bullets', () => {
  const content = { highlights: ['a', 'b'] }
  assert.deepEqual(parseValue('content', displayValue('content', content), content), content)
  assert.throws(() => parseValue('content', '{', content), /valid JSON/)
  assert.deepEqual(parseValue('authors', ' Ari \n\n Sam ', []), ['Ari', 'Sam'])
  assert.equal(parseValue('is_current', 'false'), false)
  assert.equal(parseValue('years_experience', '0.5'), 0.5)
  assert.equal(parseValue('notes', '  '), null)
  assert.deepEqual(splitLines('- First\r\n\r\n* Second\nThird'), ['First', 'Second', 'Third'])
})

test('interview sorting is stable across time zones and keeps pending entries last in either order', () => {
  const rows = [{ id: 4, status: 'pending' }, { id: 3, status: 'scheduled', start_at: '2026-12-01T09:00:00-05:00' },
    { id: 2, status: 'completed', start_at: '2026-12-01T14:00:00Z' }, { id: 1, status: 'completed', start_at: '2026-11-30T22:00:00Z' }]
  assert.deepEqual(sortedInterviews(rows, 'desc').map(i => i.id), [2, 3, 1, 4])
  assert.deepEqual(sortedInterviews(rows, 'asc').map(i => i.id), [1, 2, 3, 4])
  assert.deepEqual(rows.map(i => i.id), [4, 3, 2, 1])
})
