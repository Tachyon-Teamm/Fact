import limits from '@config/limits.json'
import type { CheckRequest } from '@/api/types'

const typeName = (mime: string) => (mime.split('/')[1] ?? mime).toUpperCase()

/** "JPEG, PNG, WEBP or PDF", derived from config/limits.json. */
export function allowedTypesText(): string {
  const names = limits.upload_types.map(typeName)
  return names.length > 1 ? `${names.slice(0, -1).join(', ')} or ${names[names.length - 1]}` : names.join('')
}

export const acceptAttr = () => limits.upload_types.join(',')
export const maxTextChars = limits.max_text_chars

/** Returns a user-facing error, or null when the file can be checked. */
export function validateFile(file: File): string | null {
  const allowed = `Use ${allowedTypesText()} up to ${limits.max_upload_mb} MB.`
  if (!limits.upload_types.includes(file.type)) return `We can't check this file type. ${allowed}`
  if (file.size > limits.max_upload_mb * 1024 * 1024) return `This file is over ${limits.max_upload_mb} MB. ${allowed}`
  return null
}

const URL_RE = /https?:\/\/[^\s<>"']+/i

/** A URL in the text goes into `url`; the text is kept unless it is only the URL. */
export function buildRequest(raw: string, client_id: string): CheckRequest {
  const text = raw.trim()
  const m = text.match(URL_RE)
  const url = m ? m[0].replace(/[.,;:!?)\]]+$/, '') : null
  const onlyUrl = url !== null && text === url
  return { text: onlyUrl || !text ? null : text, url, client_id }
}
