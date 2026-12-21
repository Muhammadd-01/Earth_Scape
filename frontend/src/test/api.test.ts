import { beforeEach, describe, expect, it } from 'vitest'
import { api, ApiError, buildQuery, errorMessage, tokenStore } from '../lib/api'
import { json, stubFetch } from './helpers'

describe('buildQuery', () => {
  it('skips empty values and repeats arrays', () => {
    expect(buildQuery({ a: 1, b: '', c: null, d: undefined, s: ['X', 'Y'] })).toBe('?a=1&s=X&s=Y')
    expect(buildQuery({})).toBe('')
  })
})

describe('api client', () => {
  // The client shares one in-flight refresh between concurrent requests and clears it on the next tick.
  beforeEach(() => new Promise((r) => setTimeout(r, 5)))

  it('attaches the bearer token and normalises errors', async () => {
    tokenStore.set('tok-1')
    const { calls } = stubFetch([['GET', '/api/thing', () => json({ detail: 'Your role does not allow this' }, 403)]])
    const err = (await api.get('/thing').catch((e: unknown) => e)) as ApiError
    expect(err).toBeInstanceOf(ApiError)
    expect(err.status).toBe(403)
    expect(errorMessage(err)).toBe('Your role does not allow this')
    expect(calls[0].auth).toBe('Bearer tok-1')
  })

  it('refreshes once on 401 and retries with the new token', async () => {
    tokenStore.set('expired')
    let n = 0
    const { calls } = stubFetch([
      ['POST', '/api/auth/refresh', () => json({ access_token: 'fresh' })],
      ['GET', '/api/data', (req) => (req.headers.get('Authorization') === 'Bearer fresh' ? json({ ok: ++n }) : json({ detail: 'expired' }, 401))],
    ])
    await expect(api.get('/data')).resolves.toEqual({ ok: 1 })
    expect(calls.map((c) => `${c.method} ${c.url}`)).toEqual(['GET /api/data', 'POST /api/auth/refresh', 'GET /api/data'])
    expect(tokenStore.get()).toBe('fresh')
  })

  it('drops the session when refresh fails', async () => {
    tokenStore.set('expired')
    let lost = false
    tokenStore.onLost(() => { lost = true })
    stubFetch([
      ['POST', '/api/auth/refresh', () => json({ detail: 'no session' }, 401)],
      ['GET', '/api/data', () => json({ detail: 'expired' }, 401)],
    ])
    await expect(api.get('/data')).rejects.toMatchObject({ status: 401 })
    expect(lost).toBe(true)
    expect(tokenStore.get()).toBeNull()
  })
})
