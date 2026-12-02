import { ApiError, request } from './client.js'

const authPath = '/auth/'
let restoringSession

export function signIn(credentials) {
  return request(authPath + 'login', { method: 'POST', body: credentials })
}

export function register(details) {
  return request(authPath + 'register', { method: 'POST', body: details })
}

export function getAuthConfig() {
  return request(authPath + 'config')
}

export function signInWithGoogle(idToken, password) {
  return request(authPath + 'google', { method: 'POST', body: { id_token: idToken, password } })
}

function csrfHeaders() {
  const cookieName = 'csrf_refresh_token='
  const cookie = document.cookie.split('; ').find((entry) => entry.startsWith(cookieName))
  return cookie ? { 'X-CSRF-TOKEN': decodeURIComponent(cookie.slice(cookieName.length)) } : null
}

// The backend rotates refresh cookies. Read the current CSRF token after acquiring the lock.
function withSessionLock(action) {
  return navigator.locks ? navigator.locks.request('applypilot-auth-session', action) : action()
}

function isSessionRejected(error) {
  return error instanceof ApiError && (error.status === 401 || error.status === 403)
}

async function refreshSession() {
  const tokens = await withSessionLock(() => {
    const headers = csrfHeaders()
    return headers ? request(authPath + 'refresh', { method: 'POST', headers }) : null
  })
  if (!tokens) return null

  const user = await request(authPath + 'me', {
    headers: { Authorization: 'Bearer ' + tokens.access_token },
  })
  return { ...tokens, user }
}

export function restoreSession() {
  // Share the request across React Strict Mode's effect reruns.
  restoringSession ??= refreshSession()
    .catch((error) => {
      if (isSessionRejected(error)) return null
      throw error
    })
    .finally(() => {
      restoringSession = undefined
    })

  return restoringSession
}

export function signOut() {
  return withSessionLock(async () => {
    const headers = csrfHeaders()
    if (!headers) return

    try {
      await request(authPath + 'logout', { method: 'POST', headers })
    } catch (error) {
      if (!isSessionRejected(error)) throw error
    }
  })
}
