import { createRef } from 'react'
import { act, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import limits from '@config/limits.json'
import { Composer, type ComposerHandle } from './Composer'

const makeFile = (name: string, type: string, size = 100) => {
  const f = new File(['x'], name, { type })
  Object.defineProperty(f, 'size', { value: size })
  return f
}
const picker = () => screen.getByTestId('file-input') as HTMLInputElement

describe('Composer', () => {
  it('rejects a 25 MB file at once, naming the limit (RF2)', () => {
    const onSubmit = vi.fn()
    render(<Composer onSubmit={onSubmit} />)
    fireEvent.change(picker(), { target: { files: [makeFile('big.png', 'image/png', 25 * 1024 * 1024)] } })
    expect(screen.getByRole('alert')).toHaveTextContent(`${limits.max_upload_mb} MB`)
    expect(screen.queryByTestId('attachment-chip')).toBeNull()
  })

  it('rejects a .docx, naming the allowed types (RF2)', () => {
    render(<Composer onSubmit={vi.fn()} />)
    fireEvent.change(picker(), {
      target: { files: [makeFile('notes.docx', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')] },
    })
    expect(screen.getByRole('alert')).toHaveTextContent('JPEG, PNG, WEBP or PDF')
    expect(screen.queryByTestId('attachment-chip')).toBeNull()
  })

  it('the picker accepts only the configured types', () => {
    render(<Composer onSubmit={vi.fn()} />)
    expect(picker().accept).toBe(limits.upload_types.join(','))
  })

  it('shows an attachment chip with a remove ×', async () => {
    render(<Composer onSubmit={vi.fn()} />)
    fireEvent.change(picker(), { target: { files: [makeFile('bill.jpg', 'image/jpeg')] } })
    expect(screen.getByTestId('attachment-chip')).toHaveTextContent('bill.jpg')
    await userEvent.click(screen.getByRole('button', { name: 'Remove attachment' }))
    expect(screen.queryByTestId('attachment-chip')).toBeNull()
  })

  it('pasting an image attaches it', () => {
    render(<Composer onSubmit={vi.fn()} />)
    const img = makeFile('paste.png', 'image/png')
    fireEvent.paste(screen.getByRole('textbox'), { clipboardData: { files: [img], items: [], types: ['Files'] } })
    expect(screen.getByTestId('attachment-chip')).toHaveTextContent('paste.png')
  })

  it('Enter sends text and file, then clears', async () => {
    const onSubmit = vi.fn()
    render(<Composer onSubmit={onSubmit} />)
    fireEvent.change(picker(), { target: { files: [makeFile('bill.jpg', 'image/jpeg')] } })
    await userEvent.type(screen.getByRole('textbox'), 'check this{Enter}')
    expect(onSubmit).toHaveBeenCalledWith({ text: 'check this', file: expect.any(File) })
    expect(screen.getByRole('textbox')).toHaveValue('')
    expect(screen.queryByTestId('attachment-chip')).toBeNull()
  })

  it('send is disabled when empty', () => {
    render(<Composer onSubmit={vi.fn()} />)
    expect(screen.getByRole('button', { name: 'Check' })).toBeDisabled()
  })

  it('a ref can prefill the text and attach a dropped file (with validation)', () => {
    const ref = createRef<ComposerHandle>()
    render(<Composer ref={ref} onSubmit={vi.fn()} />)
    act(() => ref.current!.prefill('About this: '))
    expect(screen.getByRole('textbox')).toHaveValue('About this: ')
    act(() => ref.current!.attach(makeFile('a.docx', 'application/msword')))
    expect(screen.getByRole('alert')).toBeInTheDocument()
  })
})
