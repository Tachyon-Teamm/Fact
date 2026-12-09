import { describe, expect, it } from 'vitest'
import limits from '@config/limits.json'
import { acceptAttr, buildRequest, validateFile } from './input'

const file = (name: string, type: string, sizeBytes: number) => {
  const f = new File(['x'], name, { type })
  Object.defineProperty(f, 'size', { value: sizeBytes })
  return f
}

describe('validateFile (limits from config/limits.json)', () => {
  it('accepts an allowed type under the limit', () => {
    expect(validateFile(file('a.jpg', 'image/jpeg', 1024))).toBeNull()
  })
  it('rejects a file over the size limit, naming the limit', () => {
    const msg = validateFile(file('big.png', 'image/png', 25 * 1024 * 1024))
    expect(msg).toContain(`${limits.max_upload_mb} MB`)
  })
  it('rejects a .docx, naming the allowed types', () => {
    const msg = validateFile(
      file('a.docx', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 100),
    )
    expect(msg).toContain('JPEG, PNG, WEBP or PDF')
  })
  it('builds the accept attribute from config', () => {
    expect(acceptAttr()).toBe(limits.upload_types.join(','))
  })
})

describe('buildRequest', () => {
  it('puts a lone URL in the url field', () => {
    expect(buildRequest('  https://youtu.be/abc  ', 'cid')).toEqual({ url: 'https://youtu.be/abc', text: null, client_id: 'cid' })
  })
  it('keeps the text and extracts the first URL', () => {
    expect(buildRequest('Is this true? https://x.com/p/1 shared today', 'cid')).toEqual({
      text: 'Is this true? https://x.com/p/1 shared today',
      url: 'https://x.com/p/1',
      client_id: 'cid',
    })
  })
  it('sends plain text without a url', () => {
    expect(buildRequest('Govt gives 5000', 'cid')).toEqual({ text: 'Govt gives 5000', url: null, client_id: 'cid' })
  })
})
