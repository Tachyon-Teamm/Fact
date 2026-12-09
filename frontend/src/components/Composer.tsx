import { useEffect, useImperativeHandle, useRef, useState, type ClipboardEvent, type KeyboardEvent, type Ref } from 'react'
import { ArrowUp, FileText, LoaderCircle, Paperclip, X } from 'lucide-react'
import { acceptAttr, maxTextChars, validateFile } from '@/lib/input'
import { cn } from '@/lib/utils'

export interface ComposerHandle {
  prefill: (text: string) => void
  attach: (file: File) => void
  focus: () => void
  openPicker: () => void
}

interface Props {
  onSubmit: (p: { text: string; file: File | null }) => void | Promise<void>
  busy?: boolean
  ref?: Ref<ComposerHandle>
}

const sizeText = (b: number) => (b >= 1024 * 1024 ? `${(b / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1024))} KB`)

export function Composer({ onSubmit, busy, ref }: Props) {
  const [text, setText] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const area = useRef<HTMLTextAreaElement>(null)
  const input = useRef<HTMLInputElement>(null)

  const [preview, setPreview] = useState<string | null>(null)

  /** Sets (or clears) the attachment and its local preview URL. */
  const setAttachment = (f: File | null) => {
    if (preview) URL.revokeObjectURL(preview)
    setPreview(f?.type.startsWith('image/') ? URL.createObjectURL(f) : null)
    setFile(f)
  }

  // grow with content up to a cap
  useEffect(() => {
    const el = area.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`
  }, [text])

  const attach = (f: File) => {
    const problem = validateFile(f)
    setError(problem)
    setAttachment(problem ? null : f)
  }

  useImperativeHandle(ref, () => ({
    prefill: (t: string) => {
      setText(t)
      requestAnimationFrame(() => {
        area.current?.focus()
        area.current?.setSelectionRange(t.length, t.length)
      })
    },
    attach,
    focus: () => area.current?.focus(),
    openPicker: () => input.current?.click(),
  }))

  const canSend = !busy && (text.trim().length > 0 || file !== null)

  const send = async () => {
    if (!canSend) return
    try {
      await onSubmit({ text: text.trim(), file })
      setText('')
      setAttachment(null)
      setError(null)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Something went wrong. Try again.')
    }
  }

  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault()
      void send()
    }
  }

  const onPaste = (e: ClipboardEvent<HTMLTextAreaElement>) => {
    const f = Array.from(e.clipboardData?.files ?? [])[0]
    if (f) {
      e.preventDefault()
      attach(f)
    }
  }

  return (
    <div className="w-full">
      {error && (
        <p role="alert" className="mb-2 rounded-md border border-v-false/20 bg-v-false-soft px-3 py-2 text-[13px] text-v-false">
          {error}
        </p>
      )}
      <div
        className={cn(
          'rounded-xl border bg-card shadow-[0_1px_2px_rgba(28,25,23,0.06)] transition-colors',
          'focus-within:border-primary/50 focus-within:ring-2 focus-within:ring-primary/15',
        )}
      >
        {file && (
          <div className="px-3 pt-3">
            <div
              data-testid="attachment-chip"
              className="inline-flex max-w-full items-center gap-2 rounded-lg border bg-muted/50 py-1.5 pr-1 pl-1.5"
            >
              {preview ? (
                <img src={preview} alt="" onError={() => setPreview(null)} className="size-10 shrink-0 rounded-md object-cover" />
              ) : (
                <span className="grid size-10 shrink-0 place-items-center rounded-md bg-card text-muted-foreground">
                  <FileText aria-hidden className="size-5" />
                </span>
              )}
              <span className="min-w-0">
                <span className="block truncate text-[13px] font-medium">{file.name}</span>
                <span className="block text-xs text-muted-foreground">{sizeText(file.size)}</span>
              </span>
              <button
                type="button"
                aria-label="Remove attachment"
                onClick={() => setAttachment(null)}
                className="grid size-9 shrink-0 place-items-center rounded-md text-muted-foreground hover:bg-card hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
              >
                <X aria-hidden className="size-4" />
              </button>
            </div>
          </div>
        )}
        <label htmlFor="composer-text" className="sr-only">
          Paste a forward, a claim or a link
        </label>
        <textarea
          id="composer-text"
          ref={area}
          rows={1}
          value={text}
          maxLength={maxTextChars}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={onKey}
          onPaste={onPaste}
          placeholder="Paste a forward, a claim or a link"
          className="block max-h-[200px] w-full resize-none bg-transparent px-4 pt-3.5 pb-1 text-base leading-6 outline-none placeholder:text-muted-foreground"
        />
        <div className="flex items-center justify-between px-2 pb-2">
          <button
            type="button"
            aria-label="Attach a file"
            title="Attach a photo, screenshot or PDF"
            onClick={() => input.current?.click()}
            className="grid size-10 place-items-center rounded-lg text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
          >
            <Paperclip aria-hidden className="size-5" />
          </button>
          <input
            ref={input}
            data-testid="file-input"
            type="file"
            accept={acceptAttr()}
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0]
              if (f) attach(f)
              e.target.value = ''
            }}
          />
          <button
            type="button"
            aria-label="Check"
            disabled={!canSend}
            onClick={() => void send()}
            className="grid size-10 place-items-center rounded-lg bg-primary text-primary-foreground transition-colors hover:bg-primary/90 focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:outline-none disabled:bg-muted disabled:text-muted-foreground"
          >
            {busy ? <LoaderCircle aria-hidden className="size-5 animate-spin" /> : <ArrowUp aria-hidden className="size-5" />}
          </button>
        </div>
      </div>
    </div>
  )
}
