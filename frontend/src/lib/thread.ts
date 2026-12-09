export interface UserInput {
  text?: string | null
  url?: string | null
  fileName?: string
  contentType?: string
  /** local object URL for an image preview (never uploaded anywhere else) */
  previewUrl?: string
}

export interface ThreadItem {
  job_id: string
  input: UserInput
}

export type ThreadAction =
  | { type: 'add'; item: ThreadItem }
  | { type: 'open'; item: ThreadItem }
  | { type: 'clear' }

export function threadReducer(state: ThreadItem[], action: ThreadAction): ThreadItem[] {
  switch (action.type) {
    case 'add':
      return state.some((i) => i.job_id === action.item.job_id) ? state : [...state, action.item]
    case 'open':
      return [action.item]
    case 'clear':
      return []
  }
}
