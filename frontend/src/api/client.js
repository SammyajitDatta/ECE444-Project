export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export async function request(path, { method = 'GET', body, headers, blob = false } = {}) {
  const requestHeaders = new Headers(headers)
  requestHeaders.set('Accept', 'application/json')
  if (body !== undefined && !(body instanceof FormData)) {
    requestHeaders.set('Content-Type', 'application/json')
  }

  let response
  try {
    response = await fetch('/api' + path, {
      method,
      headers: requestHeaders,
      body: body instanceof FormData ? body : JSON.stringify(body),
      credentials: 'same-origin',
      cache: 'no-store',
    })
  } catch {
    throw new ApiError('Could not reach ApplyPilot. Please try again.', 0)
  }

  if (response.status === 204) return null

  if (blob && response.ok) return response.blob()

  const data = await response.json().catch(() => null)
  if (!response.ok || !data) {
    const message = response.status === 422 && !path.startsWith('/profile') && !path.startsWith('/ai/') && !path.endsWith('/generate-resume')
      ? 'Check the information you entered and try again.'
      : data?.error || data?.msg || 'ApplyPilot could not complete the request. Please try again.'
    throw new ApiError(message, response.status)
  }

  return data
}

