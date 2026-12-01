import { request } from './client.js'
import { restoreSession } from './auth.js'

// Keep the rotated access token for subsequent edits in this editor.
export function authenticatedClient(initialToken, prefix = '') {
  let token = initialToken
  return async (path = '', method = 'GET', body, blob = false) => {
    const send = () => request(prefix + path, { method, body, blob, headers: { Authorization: 'Bearer ' + token } })
    try { return await send() }
    catch (error) {
      if (error.status !== 401) throw error
      const session = await restoreSession()
      if (!session) throw error
      token = session.access_token
      return send()
    }
  }
}
export const profileClient = token => authenticatedClient(token, '/profile')
