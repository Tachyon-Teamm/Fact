import { useEffect, useRef, useState } from 'react'
import { Upload } from 'lucide-react'
import { allowedTypesText } from '@/lib/input'
import limits from '@config/limits.json'

const hasFiles = (e: DragEvent) => Array.from(e.dataTransfer?.types ?? []).includes('Files')

/** Drop a file anywhere on the page; shows "Drop to check" while dragging. */
export function DropOverlay({ onFile }: { onFile: (f: File) => void }) {
  const [show, setShow] = useState(false)
  const depth = useRef(0)
  const cb = useRef(onFile)
  useEffect(() => {
    cb.current = onFile
  }, [onFile])

  useEffect(() => {
    const enter = (e: DragEvent) => {
      if (!hasFiles(e)) return
      e.preventDefault()
      depth.current += 1
      setShow(true)
    }
    const over = (e: DragEvent) => {
      if (hasFiles(e)) e.preventDefault()
    }
    const leave = () => {
      depth.current = Math.max(0, depth.current - 1)
      if (depth.current === 0) setShow(false)
    }
    const drop = (e: DragEvent) => {
      if (!hasFiles(e)) return
      e.preventDefault()
      depth.current = 0
      setShow(false)
      const f = e.dataTransfer?.files?.[0]
      if (f) cb.current(f)
    }
    window.addEventListener('dragenter', enter)
    window.addEventListener('dragover', over)
    window.addEventListener('dragleave', leave)
    window.addEventListener('drop', drop)
    return () => {
      window.removeEventListener('dragenter', enter)
      window.removeEventListener('dragover', over)
      window.removeEventListener('dragleave', leave)
      window.removeEventListener('drop', drop)
    }
  }, [])

  if (!show) return null
  return (
    <div className="pointer-events-none fixed inset-0 z-50 grid place-items-center bg-background/85 p-6 backdrop-blur-[2px]">
      <div className="flex w-full max-w-md flex-col items-center rounded-2xl border-2 border-dashed border-primary/50 bg-card px-6 py-12 text-center">
        <Upload aria-hidden className="size-7 text-primary" />
        <p className="mt-3 text-xl font-semibold">Drop to check</p>
        <p className="mt-1 text-[14px] text-muted-foreground">
          {allowedTypesText()}, up to {limits.max_upload_mb} MB
        </p>
      </div>
    </div>
  )
}
