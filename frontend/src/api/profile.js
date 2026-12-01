import { ApiError, request } from './client.js'
import { restoreSession } from './auth.js'

// Each login has a distinct session ID, including separate logins for one user.
// These claims only guide refresh scheduling. The API verifies every credential.
function claims(token) {
  const payload = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')
  return JSON.parse(atob(payload))
}

let latest

export function authenticatedClient(initialToken, prefix = '') {
  const original = claims(initialToken)
  const matches = other => other.sid === original.sid && other.sub === original.sub

  async function renew() {
    const session = await restoreSession()
    if (!session || !matches(claims(session.access_token))) {
      throw new ApiError('Your sign-in session changed. Please sign in again.', 401)
    }
    latest = { token: session.access_token, claims: claims(session.access_token) }
    return latest.token
  }

  return async (path = '', method = 'GET', body, blob = false) => {
    let token = latest && matches(latest.claims) ? latest.token : initialToken
    const send = () => request(prefix + path, { method, body, blob, headers: { Authorization: 'Bearer ' + token } })
    if (claims(token).exp * 1000 <= Date.now() + 5000) {
      token = await renew()
      return send()
    }
    try {
      return await send()
    } catch (error) {
      if (error.status !== 401) throw error
      token = await renew()
      return send()
    }
  }
}
export const profileClient = token => authenticatedClient(token, '/profile')
