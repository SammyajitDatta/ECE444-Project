import test from 'node:test'
import assert from 'node:assert/strict'
import { restoreSession, signOut } from '../src/api/auth.js'
import { authenticatedClient } from '../src/api/profile.js'
import { request } from '../src/api/client.js'

function cookie(t, value) {
  const old = Object.getOwnPropertyDescriptor(globalThis, 'document')
  Object.defineProperty(globalThis, 'document', { configurable: true, value: { cookie: value } })
  t.after(() => {
    if (old) Object.defineProperty(globalThis, 'document', old)
    else delete globalThis.document
  })
}

function token(sid, expiresIn) {
  const claims = { sub: '42', sid, exp: Math.floor(Date.now() / 1000) + expiresIn }
  return 'fixture.' + Buffer.from(JSON.stringify(claims)).toString('base64url') + '.fixture'
}

// Record requests so even an unexpected call caught by application code fails an assertion.
function responses(t, ...items) {
  return t.mock.method(globalThis, 'fetch', async () => {
    assert.ok(items.length, 'Unexpected request')
    return items.shift()
  })
}

test('missing refresh cookie leaves restore and logout idle', async t => {
  cookie(t, 'unrelated=value')
  const fetch = responses(t)
  assert.equal(await restoreSession(), null)
  await signOut()
  assert.equal(fetch.mock.callCount(), 0)
})

test('overlapping restores share one rotation and load the user with the returned access token', async t => {
  cookie(t, 'other=x; csrf_refresh_token=fixture%2Fnonce')
  const access = token('shared', 300)
  const fetch = responses(t, Response.json({ access_token: access }), Response.json({ id: 42 }))
  const first = restoreSession()
  assert.equal(restoreSession(), first)
  assert.deepEqual(await first, { access_token: access, user: { id: 42 } })
  const [refresh, me] = fetch.mock.calls.map(call => call.arguments)
  assert.equal(refresh[0], '/api/auth/refresh')
  assert.equal(refresh[1].headers.get('X-CSRF-TOKEN'), 'fixture/nonce')
  assert.equal(me[0], '/api/auth/me')
  assert.equal(me[1].headers.get('Authorization'), 'Bearer ' + access)
})

test('a rejected restore clears the pending request so transient failures can be retried', async t => {
  cookie(t, 'csrf_refresh_token=fixture')
  const fetch = responses(t, Response.json({}, { status: 403 }), Response.json({}, { status: 503 }))
  assert.equal(await restoreSession(), null)
  await assert.rejects(restoreSession(), { status: 503 })
  assert.equal(fetch.mock.callCount(), 2)
})

test('an expired client cannot send its pending edit after a different session signs in', async t => {
  cookie(t, 'csrf_refresh_token=fixture')
  const fetch = responses(t, Response.json({ access_token: token('different', 300) }), Response.json({ id: 42 }))
  const api = authenticatedClient(token('original', -60))
  await assert.rejects(api('/profile', 'PATCH', { city: 'Toronto' }), { status: 401 })
  assert.deepEqual(fetch.mock.calls.map(call => call.arguments[0]), ['/api/auth/refresh', '/api/auth/me'])
})

test('an unauthorized request retries once and subsequent calls reuse the rotated token', async t => {
  cookie(t, 'csrf_refresh_token=fixture')
  const old = token('retry', 300)
  const fresh = token('retry', 600)
  const fetch = responses(t, Response.json({}, { status: 401 }), Response.json({ access_token: fresh }),
    Response.json({ id: 42 }), Response.json({ saved: true }), Response.json([]))
  const api = authenticatedClient(old)
  assert.deepEqual(await api('/profile', 'PATCH', { city: 'Toronto' }), { saved: true })
  await api('/applications')
  const calls = fetch.mock.calls.map(call => call.arguments)
  assert.deepEqual(calls.map(([path]) => path), ['/api/profile', '/api/auth/refresh', '/api/auth/me', '/api/profile', '/api/applications'])
  assert.equal(calls[0][1].body, calls[3][1].body)
  assert.equal(calls[3][1].method, 'PATCH')
  assert.deepEqual([0, 3, 4].map(i => calls[i][1].headers.get('Authorization')), [old, fresh, fresh].map(t => 'Bearer ' + t))
})

test('multipart upload preserves the browser boundary and a PDF download returns its bytes', async t => {
  const fetch = responses(t, new Response(null, { status: 204 }), new Response('%PDF-fixture'))
  const form = new FormData()
  form.set('file', new File(['fixture'], 'resume.pdf'))
  assert.equal(await request('/documents', { method: 'POST', body: form }), null)
  const [, options] = fetch.mock.calls[0].arguments
  assert.equal(options.body, form)
  assert.equal(options.headers.has('Content-Type'), false)
  assert.equal(await (await request('/documents/1/download', { blob: true })).text(), '%PDF-fixture')
})
