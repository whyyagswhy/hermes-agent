// @vitest-environment jsdom
import { AssistantRuntimeProvider, type ThreadMessage, useExternalStoreRuntime } from '@assistant-ui/react'
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { markActiveComposer } from '@/app/chat/composer/focus'
import { ComposerScopeProvider, MAIN_COMPOSER_SCOPE } from '@/app/chat/composer/scope'

import { stubThreadEnvironment, stubThreadViewportSize, userMessage } from '../test-utils'

import { Thread } from '.'

stubThreadEnvironment()
stubThreadViewportSize()

const SCOPE = { ...MAIN_COMPOSER_SCOPE, sessionKey: 'chat-1' }

function Harness() {
  const runtime = useExternalStoreRuntime<ThreadMessage>({
    messages: [userMessage('user-1', 'a prompt')],
    isRunning: false,
    onNew: async () => {}
  })

  return (
    <ComposerScopeProvider value={SCOPE}>
      <AssistantRuntimeProvider runtime={runtime}>
        <Thread onRestoreToMessage={vi.fn()} sessionKey="chat-1" />
      </AssistantRuntimeProvider>
    </ComposerScopeProvider>
  )
}

afterEach(cleanup)

describe('user bubble hover actions', () => {
  it('shows distinct Reply and Restore icons at the same size', async () => {
    markActiveComposer('main')
    render(<Harness />)

    const reply = await screen.findByRole('button', { name: 'Reply' })
    const restore = await screen.findByRole('button', { name: 'Restore checkpoint' })
    const replyIcon = reply.querySelector('.codicon') as HTMLElement
    const restoreIcon = restore.querySelector('.codicon') as HTMLElement

    expect(replyIcon.classList.contains('codicon-reply')).toBe(true)
    expect(restoreIcon.classList.contains('codicon-history')).toBe(true)
    expect(restoreIcon.style.fontSize).toBe(replyIcon.style.fontSize)
    expect(restore.className).toContain('size-5')
  })
})
