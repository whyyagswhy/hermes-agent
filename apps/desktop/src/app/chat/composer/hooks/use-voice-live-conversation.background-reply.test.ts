// @vitest-environment jsdom
// A reply from a turn the live call did not ask for — a background delegate_task completion, a
// typed turn — is read aloud once at the next quiet moment instead of staying in the chat unheard.
import { act, cleanup, renderHook, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { VoiceLiveHandlers } from '@/lib/voice-live'

import { useVoiceLiveConversation } from './use-voice-live-conversation'

const transport = vi.hoisted(() => ({
  sessions: [] as { speak: ReturnType<typeof vi.fn> }[]
}))

vi.mock('@/lib/voice-live', async importOriginal => {
  const actual = (await importOriginal()) as Record<string, unknown>

  return {
    ...actual,
    VoiceLiveSession: class {
      activeDelegationId: null | string = null
      close = vi.fn()
      connected = true
      instruct = vi.fn()
      progress = vi.fn()
      sessionId: null | string = null
      setMuted = vi.fn()
      speak = vi.fn()
      think = vi.fn()
      wrapUp = vi.fn()

      contextWindow = () => []

      constructor(_handlers: VoiceLiveHandlers) {
        transport.sessions.push(this)
      }

      async start(): Promise<void> {}
    }
  }
})

vi.mock('@/lib/gemini-live', () => ({
  GeminiLiveSession: class {
    activeDelegationId: null | string = null
    close = vi.fn()
    connected = true
    instruct = vi.fn()
    progress = vi.fn()
    sessionId: null | string = null
    setMuted = vi.fn()
    speak = vi.fn()
    think = vi.fn()
    wrapUp = vi.fn()
    contextWindow = () => []

    constructor(_handlers: VoiceLiveHandlers) {
      transport.sessions.push(this)
    }

    async start(): Promise<void> {}
  }
}))

vi.mock('@/lib/realtime-socket-live', () => ({
  RealtimeSocketLiveSession: class {
    activeDelegationId: null | string = null
    close = vi.fn()
    connected = true
    instruct = vi.fn()
    progress = vi.fn()
    sessionId: null | string = null
    setMuted = vi.fn()
    speak = vi.fn()
    think = vi.fn()
    wrapUp = vi.fn()
    contextWindow = () => []
    userWordsSettled = () => true

    constructor(_engine: string, _handlers: VoiceLiveHandlers) {
      transport.sessions.push(this)
    }

    async start(): Promise<void> {}
  }
}))

const COMPLETION_REPLY = 'The photo job finished: all twelve pictures are in the folder.'

beforeEach(() => {
  transport.sessions.length = 0
})

afterEach(cleanup)

describe('live Voice call: a reply the call did not ask for', () => {
  it('reads a settled reply from a background turn once at the next quiet moment', async () => {
    let reply: null | {
      bubbles: { correction: number; id: string; text: string }[]
      corrections: number
      id: string
      pending: boolean
      text: string
    } = null
    const consume = vi.fn(() => {
      reply = null
    })

    const hook = renderHook(() =>
      useVoiceLiveConversation({
        busy: false,
        consumePendingResponse: consume,
        enabled: true,
        onSubmit: vi.fn(),
        ambientReply: () => reply,
        pendingResponse: () => null,
        seedHistory: () => []
      })
    )

    await act(async () => {
      await hook.result.current.start()
    })

    const session = transport.sessions.at(-1)

    if (!session) {
      throw new Error('the call opened no session')
    }

    await act(async () => {
      reply = {
        bubbles: [{ correction: 0, id: 'completion-1', text: COMPLETION_REPLY }],
        corrections: 0,
        id: 'completion-1',
        pending: false,
        text: COMPLETION_REPLY
      }
    })

    await waitFor(() => expect(session.speak).toHaveBeenCalledWith(null, COMPLETION_REPLY), { timeout: 5_000 })
    await waitFor(() => expect(consume).toHaveBeenCalled())
    expect(session.speak.mock.calls.filter(([, text]) => text === COMPLETION_REPLY)).toHaveLength(1)
  })
})
