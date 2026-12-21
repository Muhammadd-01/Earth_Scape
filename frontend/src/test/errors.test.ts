import { describe, expect, it } from 'vitest'
import { ApiError, errorMessage } from '../lib/api'

describe('errorMessage never shows technical text', () => {
  it('passes through messages written for people', () => {
    expect(errorMessage(new ApiError(409, 'Email already registered'))).toBe('Email already registered')
  })
  it('hides server errors', () => {
    expect(errorMessage(new ApiError(500, 'Traceback (most recent call last): File "app/main.py", line 3'))).toMatch(/^Something went wrong/)
  })
  it('hides technical messages on client errors', () => {
    expect(errorMessage(new ApiError(400, "KeyError: 'station_id' at pymongo.cursor"))).toMatch(/not valid/)
    expect(errorMessage(new ApiError(404, 'Request failed (404)'))).toMatch(/couldn't find/)
  })
  it('explains network, permission and rate-limit failures', () => {
    expect(errorMessage(new TypeError('Failed to fetch'))).toMatch(/couldn't reach/)
    expect(errorMessage(new ApiError(403, 'Request failed (403)'))).toMatch(/permission/)
    expect(errorMessage(new ApiError(429, 'Request failed (429)'))).toMatch(/wait a minute/)
  })
  it('turns field errors into a readable sentence', () => {
    expect(errorMessage(new ApiError(422, 'Validation failed', [{ field: 'body.full_name', message: 'too short' }]))).toBe('Please check full name: Too short.')
  })
  it('never echoes a plain JavaScript error', () => {
    expect(errorMessage(new Error("Cannot read properties of undefined (reading 'map')"))).toMatch(/^Something went wrong/)
  })
})
