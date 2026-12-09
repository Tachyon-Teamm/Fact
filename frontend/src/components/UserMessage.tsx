import { FileText } from 'lucide-react'
import type { UserInput } from '@/lib/thread'
import { hostOf } from '@/lib/format'
import { Favicon } from './Favicon'

/** The user's message on the right: text, a link preview or an image thumbnail. */
export function UserMessage({ input }: { input: UserInput }) {
  const host = input.url ? hostOf(input.url) : ''
  const isVideo = /(^|\.)youtube\.com$|^youtu\.be$/.test(host)
  return (
    <div data-testid="user-message" className="flex justify-end">
      <div className="flex max-w-[88%] min-w-0 flex-col items-end gap-2 sm:max-w-[80%]">
        {input.previewUrl && (
          <img
            src={input.previewUrl}
            alt={input.fileName ? `Your upload: ${input.fileName}` : 'Your upload'}
            className="max-h-56 max-w-full rounded-xl border object-contain"
          />
        )}
        {input.fileName && !input.previewUrl && (
          <span className="inline-flex max-w-full items-center gap-2 rounded-xl border bg-card px-3 py-2 text-[14px]">
            <FileText aria-hidden className="size-4 shrink-0 text-muted-foreground" />
            <span className="truncate">{input.fileName}</span>
          </span>
        )}
        {input.url && (
          <a
            href={input.url}
            target="_blank"
            rel="noopener noreferrer"
            className="flex w-full max-w-sm min-w-0 items-center gap-3 rounded-xl border bg-card px-3 py-2.5 hover:border-primary/40"
          >
            <Favicon domain={host} className="size-5" />
            <span className="min-w-0">
              <span className="block text-[14px] font-medium">{isVideo ? 'YouTube video' : host}</span>
              <span className="block truncate text-[13px] text-muted-foreground">{input.url}</span>
            </span>
          </a>
        )}
        {input.text && (
          <p className="rounded-2xl rounded-br-md bg-secondary px-4 py-2.5 text-[15px] leading-6 whitespace-pre-wrap [overflow-wrap:anywhere]">
            {input.text}
          </p>
        )}
      </div>
    </div>
  )
}
