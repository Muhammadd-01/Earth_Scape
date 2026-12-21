import { describe, expect, it } from 'vitest'
import { fmtBytes, fmtDuration, fmtNum, tempColor } from '../lib/format'

describe('formatters', () => {
  it('never invents a value for missing data', () => {
    expect(fmtNum(null)).toBe('—')
    expect(fmtNum(undefined)).toBe('—')
    expect(fmtNum(Number.NaN)).toBe('—')
    expect(fmtBytes(null)).toBe('—')
    expect(fmtDuration(undefined)).toBe('—')
  })
  it('formats bytes and durations', () => {
    expect(fmtBytes(512)).toBe('512 B')
    expect(fmtBytes(1536)).toBe('1.5 KB')
    expect(fmtBytes(134217728)).toBe('128 MB')
    expect(fmtDuration(26.04)).toBe('26.0 s')
    expect(fmtDuration(125)).toBe('2 min 5 s')
  })
  it('maps temperatures onto a colour scale', () => {
    expect(tempColor(-30)).not.toBe(tempColor(40))
    expect(typeof tempColor(null)).toBe('string')
  })
})
