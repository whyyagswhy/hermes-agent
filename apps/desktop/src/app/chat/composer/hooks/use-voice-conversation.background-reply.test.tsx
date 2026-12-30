// A reply no spoken request asked for — a background delegate_task completion's turn, or a typed
// turn in this chat — is spoken during an open call once its turn has settled, and said once.
import { act, cleanup, renderHook, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { type ChatMessage, collectUnspokenTurnSpeech, textPart } from '@/lib/chat-messages'
import { $autoSpeakReplies } from '@/store/voice-prefs'

import type { MicRecording } from './use-mic-recorder'
import { useVoiceConversation } from './use-voice-conversation'

const mocks = vi.hoisted(() => ({
  heard: [] as string[],
  started: [] as string[]
}))

function playOnSpeaker(text: string): Promise<boolean> {
  mocks.started.push(text)

  return new Promise(resolve => {
    const timer = setTimeout(() => {
      mocks.heard.push(text)
      resolve(true)
    }, 20)

    void timer
  })
}

vi.mock('@/lib/voice-barge-in', () => ({
  monitorSpeechDuringPlayback: () => () => undefined
}))
vi.mock('@/lib/voice-playback', () => ({
  markVoicePlaybackInterrupted: vi.fn(),
  playSpeechText: (text: string) => playOnSpeaker(text),
  startSpeechStream: vi.fn(async () => null),
  stopVoicePlayback: vi.fn(),
  takeVoicePlaybackInterrupted: vi.fn(() => false)
}))
vi.mock('@/lib/thinking-sound', () => ({ startThinkingSound: vi.fn(), stopThinkingSound: vi.fn() }))
vi.mock('@/store/notifications', () => ({ notify: vi.fn(), notifyError: vi.fn() }))
vi.mock('@/i18n', () => ({
  useI18n: () => ({
    t: {
      notifications: {
        voice: {
          ackCode: 'Working on it.',
          ackDefault: 'One moment.',
          ackSteer: 'Got it.',
          ackWeb: 'Checking that now.'
        }
      }
    }
  })
}))

const micHandle = {
  cancel: vi.fn(),
  start: vi.fn(async () => undefined),
  stop: vi.fn<() => Promise<MicRecording | null>>(async () => null)
}

vi.mock('./use-mic-recorder', async () => ({
  openSharedMic: (await import('@/test/fake-shared-mic')).openFakeSharedMic,
  useMicRecorder: () => ({ handle: micHandle, levelStore: { get: () => 0, listen: () => () => undefined } })
}))

interface Reply {
  id: string
  pending: boolean
  text: string
}

const COMPLETION_REPLY = 'The photo job finished: all twelve pictures are in the folder.'

function thread() {
  const messages: ChatMessage[] = [{ id: 'u1', parts: [textPart('Tell me when the photos finish.')], role: 'user' }]
  let spokenId: null | string = null
  let running = () => false

  return {
    bindBusy: (busy: () => boolean) => (running = busy),
    consume: () => {
      spokenId = messages.findLast(message => message.role === 'assistant')?.id ?? spokenId
    },
    messages,
    pending: (): null | Reply =>
      collectUnspokenTurnSpeech(messages, spokenId, message => message.voiceAside === true, { turnRunning: running() }),
    /** The hidden-prompt reply selector: the reply carries afterHiddenPrompt like a completion's. */
    ambient: (): null | Reply => {
      const last = messages.findLast(message => message.role === 'assistant')

      return last?.afterHiddenPrompt ? collectUnspokenTurnSpeech(messages, spokenId, message => message.voiceAside === true, { turnRunning: running() }) : null
    },
    replies: {
      push: (reply: Reply) => {
        const at = messages.findIndex(message => message.id === reply.id)
        const row: ChatMessage = {
          afterHiddenPrompt: true,
          id: reply.id,
          parts: [textPart(reply.text)],
          pending: reply.pending,
          role: 'assistant'
        }

        if (at >= 0) {
          messages[at] = row
        } else {
          messages.push(row)
        }
      }
    }
  }
}

async function openCall() {
  const chat = thread()
  let busyNow = false
  chat.bindBusy(() => busyNow)

  const hook = renderHook(
    ({ busy }) =>
      useVoiceConversation({
        asideRows: () => 0,
        ambientReply: chat.ambient,
        busy,
        consumePendingResponse: chat.consume,
        enabled: true,
        onInterrupt: vi.fn(),
        onSubmit: vi.fn(),
        onTranscribeAudio: async () => 'How are the photos?',
        pendingResponse: chat.pending
      }),
    { initialProps: { busy: false } }
  )

  const setBusy = (busy: boolean) => {
    busyNow = busy
    hook.rerender({ busy })
  }

  await act(async () => {
    await hook.result.current.start()
  })
  await waitFor(() => expect(hook.result.current.status).toBe('listening'))

  return { chat, hook, setBusy }
}

beforeEach(() => {
  $autoSpeakReplies.set(true)
  vi.clearAllMocks()
  mocks.heard.length = 0
  mocks.started.length = 0
})

afterEach(() => {
  $autoSpeakReplies.set(false)
  cleanup()
})

describe('chained Voice Chat: a reply the call did not ask for', () => {
  it('speaks a background completion reply once its turn settles, and only then', async () => {
    const { chat, hook, setBusy } = await openCall()

    await act(async () => {
      chat.replies.push({ id: 'assistant-stream-1', pending: true, text: 'Checking the photo folder.' })
      setBusy(true)
    })
    await act(async () => {
      await new Promise(resolve => setTimeout(resolve, 200))
    })
    expect(mocks.started).toEqual([])

    await act(async () => {
      chat.replies.push({ id: 'assistant-stream-1', pending: false, text: COMPLETION_REPLY })
      setBusy(false)
    })

    await waitFor(() => expect(mocks.heard).toContain(COMPLETION_REPLY), { timeout: 4_000 })
    expect(mocks.heard.filter(line => line === COMPLETION_REPLY)).toHaveLength(1)
    await waitFor(() => expect(chat.pending()).toBeNull())
    await waitFor(() => expect(['idle', 'listening']).toContain(hook.result.current.status))
  })
})
