import { $focusedAgentOwner } from '@/store/focused-agent'
import { $gateway } from '@/store/gateway'
import { requestForSessionProfile } from '@/store/session-request-router'
import { knownOwnerForSession } from '@/store/session-states'

function ambientGatewayRequest<T>(
  method: string,
  params?: Record<string, unknown>,
  timeoutMs?: number
): Promise<T> {
  const gateway = $gateway.get()

  if (!gateway) {
    return Promise.reject(new Error('Hermes gateway unavailable'))
  }

  const body = params ?? {}

  return timeoutMs === undefined ? gateway.request<T>(method, body) : gateway.request<T>(method, body, timeoutMs)
}

/** Gateway JSON-RPC door for the plugin host. Session-scoped calls go to the
 *  session's own profile: a `session_id` resolves its known owner, and
 *  `session.create` uses the focused chat's owner. Without an owner they ride
 *  the ambient gateway as before. */
export function requestHostGateway<T>(
  method: string,
  params: Record<string, unknown> = {},
  timeoutMs?: number
): Promise<T> {
  const body = params ?? {}
  const sessionId = typeof body.session_id === 'string' ? body.session_id.trim() : ''
  const focusedOwner = $focusedAgentOwner.get()
  const owner = sessionId
    ? knownOwnerForSession(sessionId)
    : method === 'session.create' && focusedOwner?.connectionId.trim()
      ? focusedOwner
      : undefined

  if (!owner) {
    return ambientGatewayRequest<T>(method, body, timeoutMs)
  }

  return timeoutMs === undefined
    ? requestForSessionProfile<T>(owner, ambientGatewayRequest, method, body)
    : requestForSessionProfile<T>(owner, ambientGatewayRequest, method, body, timeoutMs)
}
