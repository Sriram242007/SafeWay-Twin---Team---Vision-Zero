import { readFileSync, readdirSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { api } from './client.js'

const SRC = new URL('../', import.meta.url)

describe('api client', () => {
  it('has every method the pages call', () => {
    const called = new Set()
    for (const file of readdirSync(SRC, { recursive: true })) {
      if (!/\.jsx?$/.test(file) || file.endsWith('.test.js')) continue
      const text = readFileSync(new URL(file.replaceAll('\\', '/'), SRC), 'utf8')
      for (const [, name] of text.matchAll(/\bapi\.([A-Za-z]+)\(/g)) called.add(name)
    }
    expect(called.size).toBeGreaterThan(10)
    expect([...called].filter((name) => typeof api[name] !== 'function')).toEqual([])
  })
})
