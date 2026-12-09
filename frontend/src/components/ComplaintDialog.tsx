import { useEffect, useState } from 'react'
import Markdown from 'react-markdown'
import { Check, Copy, ExternalLink } from 'lucide-react'
import { draftComplaint } from '@/api/client'
import type { ComplaintDraft } from '@/api/types'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'

interface Props {
  jobId: string
  lineNo: number | null
  onClose: () => void
}

/** Shows the backend's complaint draft (template-filled), with Copy and a link to the portal. */
export function ComplaintDialog({ jobId, lineNo, onClose }: Props) {
  const [draft, setDraft] = useState<ComplaintDraft | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    if (lineNo === null) return
    let live = true
    draftComplaint(jobId, lineNo)
      .then((d) => live && setDraft(d))
      .catch((e: unknown) => live && setError(e instanceof Error ? e.message : 'Could not draft the complaint.'))
    return () => {
      live = false
    }
  }, [jobId, lineNo])

  const copy = async () => {
    if (!draft) return
    await navigator.clipboard.writeText(draft.draft_md)
    setCopied(true)
  }

  return (
    <Dialog open={lineNo !== null} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[85dvh] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Complaint draft</DialogTitle>
          <DialogDescription>{draft ? `For ${draft.authority}. Check the details before you send it.` : 'Preparing the draft…'}</DialogDescription>
        </DialogHeader>
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        {draft && (
          <>
            <div className="rounded-md border bg-muted/40 p-4 text-[15px] leading-6 [overflow-wrap:anywhere] [&_p+p]:mt-3 [&_strong]:font-semibold [&_ul]:list-disc [&_ul]:pl-5">
              <Markdown>{draft.draft_md}</Markdown>
            </div>
            <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
              <Button variant="outline" onClick={copy} className="min-h-10">
                {copied ? <Check aria-hidden /> : <Copy aria-hidden />}
                {copied ? 'Copied' : 'Copy'}
              </Button>
              <Button asChild className="min-h-10">
                <a href={draft.portal_url} target="_blank" rel="noopener noreferrer">
                  Open portal
                  <ExternalLink aria-hidden />
                </a>
              </Button>
            </div>
          </>
        )}
      </DialogContent>
    </Dialog>
  )
}
