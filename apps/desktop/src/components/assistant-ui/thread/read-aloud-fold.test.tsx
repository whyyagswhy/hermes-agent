import type { ThreadMessage } from '@assistant-ui/react'
import { cleanup, fireEvent, render, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import { stubThreadEnvironment, stubThreadViewportSize, ThreadRuntime, userMessage } from '../test-utils'
import { Thread } from '../thread'

const mocks = vi.hoisted(() => ({
  playSpeechText: vi.fn(async (_text: string, _options: unknown) => true),
  stopVoicePlayback: vi.fn()
}))

vi.mock('@/lib/voice-playback', () => mocks)

stubThreadEnvironment()
stubThreadViewportSize()

beforeEach(() => {
  mocks.playSpeechText.mockClear()
})

afterEach(() => {
  cleanup()
})

const NOTE = 'Now checking free disk space with df.'
const ANSWER = 'Disk usage is 42% full.'

const call = {
  type: 'tool-call' as const,
  toolCallId: 'df-1',
  toolName: 'terminal',
  args: { command: 'df -h' },
  argsText: JSON.stringify({ command: 'df -h' }),
  result: { exit_code: 0, stdout: 'Filesystem Use% / 42%' }
}

const settled = (content: unknown[]) =>
  ({
    id: 'a-1',
    role: 'assistant',
    content,
    status: { type: 'complete', reason: 'stop' },
    createdAt: new Date('2026-12-01T00:00:00.000Z'),
    metadata: { unstable_state: null, unstable_annotations: [], unstable_data: [], steps: [], custom: {} }
  }) as unknown as ThreadMessage

it('plain Read aloud skips the notes folded under Worked for', async () => {
  const { container } = render(
    <ThreadRuntime
      messages={[
        userMessage(),
        settled([{ type: 'text', text: NOTE }, call, { type: 'text', text: ANSWER }])
      ]}
    >
      <Thread />
    </ThreadRuntime>
  )

  const summary = await waitFor(() => {
    const line = container.querySelector<HTMLElement>('[data-slot="aui_turn-work-summary"]')
    if (!line) {
      throw new Error('Worked for line not rendered yet')
    }
    return line
  })
  expect(summary.textContent).toContain('Worked')

  const actions = container.querySelector('[data-slot="aui_msg-actions"]') as HTMLElement
  fireEvent.click(within(actions).getByRole('button', { name: /read aloud/i }))

  await waitFor(() => expect(mocks.playSpeechText).toHaveBeenCalledTimes(1))
  expect(mocks.playSpeechText.mock.calls[0]?.[0]).toBe(ANSWER)
})
