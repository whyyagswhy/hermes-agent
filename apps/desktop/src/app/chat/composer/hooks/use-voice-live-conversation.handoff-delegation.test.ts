// @vitest-environment jsdom
import { act, cleanup, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { VoiceLiveHandlers } from '@/lib/voice-live'

import { useVoiceLiveConversation } from './use-voice-live-conversation'

const transport = vi.hoisted(() => ({
  handOffs: 0,
  handlers: [] as VoiceLiveHandlers[],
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
      // Like the GPT-Live transport, every hand-off gets an id its reading is reported by.
      speak = vi.fn(() => ++transport.handOffs)
      think = vi.fn()
      wrapUp = vi.fn()

      contextWindow = () => []

      constructor(handlers: VoiceLiveHandlers) {
        transport.handlers.push(handlers)
        transport.sessions.push(this)
      }

      async start(): Promise<void> {}
    }
  }
})

interface VoiceReply {
  bubbles: { correction: number; id: string; text: string }[]
  corrections: number
  id: string
  pending: boolean
  text: string
}

const voiceReply = (pending: boolean, [id, text]: [string, string]): VoiceReply => ({
  bubbles: [{ correction: 0, id, text }],
  corrections: 0,
  id,
  pending,
  text
})

// GPT-Live treats any commentary stamped with a delegation id as the task's result and closes the
// task once it is voiced. Progress commentary handed over while the turn is still streaming must
// therefore carry no delegation id; only the settled result may name the delegation.
describe('GPT-Live hand-off delegation id', () => {
  beforeEach(() => {
    transport.handlers.length = 0
    transport.handOffs = 0
    transport.sessions.length = 0
    vi.useFakeTimers()
  })
  afterEach(() => {
    cleanup()
    vi.useRealTimers()
  })

  it('names the delegation only on the settled reply, never on mid-turn progress commentary', async () => {
    let reply: null | VoiceReply = null
    const hook = renderHook(({ busy }) =>
      useVoiceLiveConversation({
        busy,
        consumePendingResponse: () => {
          reply = null
        },
        enabled: true,
        mode: 'gpt-live',
        onSubmit: vi.fn(),
        pendingResponse: () => reply,
        seedHistory: () => []
      }), { initialProps: { busy: false } }
    )

    const wait = (ms: number) => act(async () => {
      await vi.advanceTimersByTimeAsync(ms)
    })

    await act(async () => {
      await hook.result.current.start()
    })
    const handlers = transport.handlers.at(-1)!
    const session = transport.sessions.at(-1)!

    act(() => {
      void handlers.onDelegation('d1', [{ endMs: 1, speaker: 'user', startMs: 0, text: 'check the build' }])
    })
    hook.rerender({ busy: true })
    await wait(3_000)

    // The turn is still running: the first sentence is spoken as progress commentary.
    reply = voiceReply(true, ['a1', 'The first check passed. The second'])
    await wait(2_000)

    expect(session.speak.mock.calls).toContainEqual([null, 'The first check passed.'])

    // The turn settles: the rest of the answer is the delegation's result.
    reply = voiceReply(false, ['a1', 'The first check passed. The second one is running.'])
    hook.rerender({ busy: false })
    await wait(5_000)

    expect(session.speak.mock.calls).toContainEqual(['d1', 'The second one is running.'])
    expect(session.speak.mock.calls.filter(([id]) => id === 'd1')).toHaveLength(1)
  })

  it('hands unheard progress commentary over again while the turn still holds the call', async () => {
    let reply: null | VoiceReply = null
    const hook = renderHook(({ busy }) =>
      useVoiceLiveConversation({
        busy,
        consumePendingResponse: () => {
          reply = null
        },
        enabled: true,
        mode: 'gpt-live',
        onSubmit: vi.fn(),
        pendingResponse: () => reply,
        seedHistory: () => []
      }), { initialProps: { busy: false } }
    )

    const wait = (ms: number) => act(async () => {
      await vi.advanceTimersByTimeAsync(ms)
    })

    await act(async () => {
      await hook.result.current.start()
    })
    const handlers = transport.handlers.at(-1)!
    const session = transport.sessions.at(-1)!

    act(() => {
      void handlers.onDelegation('d1', [{ endMs: 1, speaker: 'user', startMs: 0, text: 'check the build' }])
    })
    hook.rerender({ busy: true })
    await wait(3_000)

    reply = voiceReply(true, ['a1', 'The first check passed. The second'])
    await wait(2_000)
    expect(session.speak.mock.calls).toContainEqual([null, 'The first check passed.'])

    // GPT-Live never started reading that progress commentary: it reports the hand-off by its id.
    const handOffId = session.speak.mock.results[0].value as number
    act(() => handlers.onSpeechUnheard?.([handOffId], null, 'The first check passed.'))
    await wait(1_000)

    expect(session.speak.mock.calls.filter(([id]) => id === null).length).toBeGreaterThanOrEqual(2)
  })
})
