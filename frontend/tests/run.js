import assert from 'node:assert/strict'
import { readdirSync } from 'node:fs'

// Explicit discovery works without granting read access to the project root.
const files = readdirSync(new URL('.', import.meta.url)).filter(name => name.endsWith('.test.js')).sort()
assert.ok(files.length, 'No frontend unit tests found')
for (const file of files) await import(new URL(file, import.meta.url))
