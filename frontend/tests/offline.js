import { readFileSync } from 'node:fs'
import { registerHooks } from 'node:module'
import { fileURLToPath } from 'node:url'

// The npm test command also restricts filesystem and network access.
const allowed = new Set(['PATH', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'TMPDIR', 'LANG', 'TZ'])
for (const name of Object.keys(process.env)) {
  if (!allowed.has(name.toUpperCase())) delete process.env[name]
}
process.env.NODE_ENV = 'test'
globalThis.fetch = async () => { throw new Error('Unexpected fetch in offline unit test') }

const { transformSync } = await import('rolldown/utils')
registerHooks({
  load(url, context, nextLoad) {
    if (!url.endsWith('.jsx')) return nextLoad(url, context)
    const path = fileURLToPath(url)
    const result = transformSync(path, readFileSync(path, 'utf8'), { jsx: { runtime: 'automatic' } })
    if (result.errors.length) throw new Error(result.errors.map(error => error.message).join('\n'))
    return { format: 'module', source: result.code, shortCircuit: true }
  },
})
