// @vitest-environment jsdom
import { AssistantRuntimeProvider, useExternalStoreRuntime } from '@assistant-ui/react'
import type { ThreadMessageLike } from '@assistant-ui/react'
import { act, cleanup, fireEvent, render } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { I18nProvider } from '@/i18n'
import { mainComposerScope } from '@/store/composer'

import { composerPlainText, RICH_INPUT_SLOT } from './rich-editor'
import type { ChatBarState } from './types'

import { ChatBar } from './index'

afterEach(cleanup)

// THE INVARIANT: a paste during an uncommitted IME composition is left to the
// browser. Chromium cannot survive a DOM mutation mid-composition: rewriting
// the selection from our paste handler ends the composition with the pasted
// text and drops the preedit. The handler must not intercept the event while
// composing, and must still own it everywhere else.

const state: ChatBarState = {
  model: { canSwitch: false, model: '', provider: '' },
  tools: { enabled: false, label: '' },
  voice: { enabled: false, active: false }
}

function Harness() {
  const runtime = useExternalStoreRuntime({
    convertMessage: (message: ThreadMessageLike) => message,
    isRunning: false,
    messages: [] as ThreadMessageLike[],
    onNew: async () => {}
  })

  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <MemoryRouter>
        <I18nProvider configClient={null} initialLocale="en">
          <ChatBar
            busy={false}
            disabled={false}
            gateway={null}
            onCancel={vi.fn()}
            onSubmit={vi.fn(async () => true)}
            state={state}
          />
        </I18nProvider>
      </MemoryRouter>
    </AssistantRuntimeProvider>
  )
}

function pasteInto(editor: HTMLElement, text: string) {
  Object.defineProperty(editor, 'isContentEditable', { configurable: true, value: true })
  editor.focus()

  const event = new Event('paste', { bubbles: true, cancelable: true }) as ClipboardEvent

  Object.defineProperty(event, 'clipboardData', {
    value: {
      getData: (type: string) => (type === 'text' || type === 'text/plain' ? text : ''),
      files: [],
      items: []
    }
  })

  act(() => {
    fireEvent(editor, event)
  })

  return event
}

describe('pasting while an IME composition is active', () => {
  afterEach(() => {
    mainComposerScope.clear()
  })

  it('lets the browser handle the paste instead of inserting the text itself', () => {
    const { container } = render(<Harness />)
    const editor = container.querySelector<HTMLElement>(`[data-slot="${RICH_INPUT_SLOT}"]`)!

    act(() => {
      fireEvent.compositionStart(editor)
    })

    const event = pasteInto(editor, 'TEST')

    expect(event.defaultPrevented).toBe(false)
    expect(composerPlainText(editor)).toBe('')
  })

  it('owns the paste again once the composition ends', () => {
    const { container } = render(<Harness />)
    const editor = container.querySelector<HTMLElement>(`[data-slot="${RICH_INPUT_SLOT}"]`)!

    act(() => {
      fireEvent.compositionStart(editor)
      fireEvent.compositionEnd(editor, { data: '' })
    })

    const event = pasteInto(editor, 'TEST')

    expect(event.defaultPrevented).toBe(true)
    expect(composerPlainText(editor)).toContain('TEST')
  })
})
