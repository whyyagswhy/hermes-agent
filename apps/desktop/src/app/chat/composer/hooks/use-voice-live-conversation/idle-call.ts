import { wrapUpLine } from '@/lib/voice-live'
import { capSpokenReply, cutReplyClosing } from '@/lib/voice-reply-length'

import type { PendingVoiceResponse } from '../live-voice-corrections'

export interface IdleCallPhase {
  /** The newest unspoken reply to a turn nobody in the UI asked for, or null. */
  ambientReply: () => PendingVoiceResponse | null
  /** The ambient reply already read or present when the call opened: never read again. */
  ambientSeen: { id: null | string }
  busy: () => boolean
  consumePendingResponse: () => void
  /** Still this call's session and no delegation holds the call. */
  current: () => boolean
  floorFree: (now: number) => boolean
  /** A waiting request's admission has started: it takes the call over as its own turn. */
  promote: () => void
  queued: () => boolean
  /** Say a line as the voice's commentary; the text is already cut to a speakable length. */
  speak: (text: string) => void
}

/**
 * The call's loop while no delegation holds it: a waiting request takes over as its admission's
 * turn starts, and a reply to a turn nobody in the UI asked for (a background completion's wake, a
 * goal continuation) is read aloud once at the next quiet moment instead of staying unheard.
 */
export function idleCallPhase({
  ambientReply,
  ambientSeen,
  busy,
  consumePendingResponse,
  current,
  floorFree,
  promote,
  queued,
  speak
}: IdleCallPhase): () => void {
  const tick = () => {
    if (!current()) {
      return
    }

    if (queued()) {
      promote()

      return
    }

    const now = Date.now()
    const response = busy() ? null : ambientReply()

    if (!response || response.pending || response.stopped || response.id === ambientSeen.id || !floorFree(now)) {
      return
    }

    ambientSeen.id = response.id
    const capped = capSpokenReply(response.text, { streaming: false })
    speak(capped.cut ? cutReplyClosing(capped, wrapUpLine(capped.options.length > 0 ? 0 : capped.remainingItems)) : capped.text)
    consumePendingResponse()
  }

  const timer = window.setInterval(tick, 200)

  return () => window.clearInterval(timer)
}
