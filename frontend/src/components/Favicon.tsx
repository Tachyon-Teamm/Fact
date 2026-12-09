import { useState } from 'react'
import { Globe } from 'lucide-react'

/** The domain's own favicon, falling back to a globe icon. */
export function Favicon({ domain, className = 'size-4' }: { domain: string; className?: string }) {
  const [broken, setBroken] = useState(false)
  if (broken || !domain) return <Globe aria-hidden className={`${className} shrink-0 text-muted-foreground`} />
  return (
    <img
      src={`https://${domain}/favicon.ico`}
      alt=""
      loading="lazy"
      referrerPolicy="no-referrer"
      onError={() => setBroken(true)}
      className={`${className} shrink-0 rounded-sm`}
    />
  )
}
