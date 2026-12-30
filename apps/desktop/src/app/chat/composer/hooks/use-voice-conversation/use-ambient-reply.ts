import { type RefObject, useEffect, useRef } from 'react'

import { userBeingHeard } from '../voice-conversation-owed'
import type { PendingVoiceResponse } from '../voice-conversation-speech'

export interface AmbientReplyGate {
  /** The newest unspoken reply to a turn nobody in the UI asked for, or null. */
  ambientReply?: () => PendingVoiceResponse | null
  /** The conversation's awaiting flag: set true, the driver opens speech from it like any reply. */
  awaitingSpokenResponse: RefObject<boolean>
  bargeCapturePending: RefObject<boolean>
  busy: boolean
  /** The open conversation; a call that cannot speak (`speaks === false`) reads nothing. */
  conversation: RefObject<{ speaks: boolean } | null>
  enabled: boolean
  /** The mic take's cancel (ends listening before the reply speaks). */
  handle: { cancel: () => void }
  /** Something holds the reply for an aside follow-up (useSpokenReply). */
  held: () => boolean
  muted: boolean
  pendingResponse: () => PendingVoiceResponse | null
  setStatus: (status: 'thinking') => void
  status: string
  statusRef: RefObject<string>
  /** The take the listener opened; cancelled with the handle. */
  takeRef: RefObject<{ cancel: () => void } | null>
}

/**
 * Speaks a reply to a turn nobody in the UI asked for — a background delegate_task completion's
 * wake, a goal continuation — during an open Voice Chat. A reply already present when the call
 * opened is old and stays unspoken; a newer one waits for its turn to settle and the user to be
 * quiet, then speaks from the awaiting state a spoken reply uses.
 */
export function useAmbientReply({
  ambientReply,
  awaitingSpokenResponse,
  bargeCapturePending,
  busy,
  conversation,
  enabled,
  handle,
  held,
  muted,
  pendingResponse,
  setStatus,
  status,
  statusRef,
  takeRef
}: AmbientReplyGate) {
  const ambient = ambientReply?.() ?? null
  const ambientId = ambient?.id ?? null
  const ambientPending = ambient?.pending ?? false
  const canSpeak = Boolean(conversation.current) && conversation.current?.speaks !== false
  const wasEnabledRef = useRef(false)
  const seenRef = useRef<null | string>(null)

  // eslint-disable-next-line hermes-desktop/no-atom-mirrored-ref -- legitimate non-atom ref write (see eslint rule comment)
  useEffect(() => {
    if (!enabled) {
      wasEnabledRef.current = false
      seenRef.current = null

      return
    }

    if (!wasEnabledRef.current) {
      wasEnabledRef.current = true
      seenRef.current = ambientId

      return
    }

    if (muted || busy || ambientPending || !ambientId || ambientId === seenRef.current || !canSpeak
        || awaitingSpokenResponse.current || status === 'speaking' || held()
        || userBeingHeard(bargeCapturePending.current, statusRef.current)) {
      return
    }

    const response = pendingResponse()

    if (!response || response.id !== ambientId || response.pending) {
      return
    }

    seenRef.current = ambientId
    handle.cancel()
    takeRef.current?.cancel()
    takeRef.current = null
    awaitingSpokenResponse.current = true
    setStatus('thinking')
  }, [ambientId, ambientPending, awaitingSpokenResponse, bargeCapturePending, busy, canSpeak, enabled, handle, held, muted, pendingResponse, setStatus, status, statusRef, takeRef])
}
