import { act, renderHook } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { useInstallPrompt } from './useInstallPrompt'

describe('useInstallPrompt', () => {
  it('captures beforeinstallprompt and prompts on demand', async () => {
    const { result } = renderHook(() => useInstallPrompt())
    expect(result.current.canInstall).toBe(false)

    const prompt = vi.fn().mockResolvedValue(undefined)
    const ev = Object.assign(new Event('beforeinstallprompt', { cancelable: true }), {
      prompt,
      userChoice: Promise.resolve({ outcome: 'accepted' as const }),
    })
    act(() => {
      window.dispatchEvent(ev)
    })
    expect(ev.defaultPrevented).toBe(true)
    expect(result.current.canInstall).toBe(true)

    let outcome: string | null = null
    await act(async () => {
      outcome = await result.current.promptInstall()
    })
    expect(prompt).toHaveBeenCalledOnce()
    expect(outcome).toBe('accepted')
    expect(result.current.canInstall).toBe(false)
  })
})
