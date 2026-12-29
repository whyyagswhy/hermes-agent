import type { ModelOptionsResult } from '@hermes/shared'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { renderHook } from '@testing-library/react'
import { expect, it } from 'vitest'

import { modelOptionsQueryKey } from '@/lib/model-options'

import { useChatBarState } from './use-chat-bar-state'

it('forwards the serving fallback reported by model.options to the composer state', () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } })
  client.setQueryData(modelOptionsQueryKey('default', 'sid', undefined), {
    model: 'gpt-6.3-astra',
    provider: 'custom',
    providers: [],
    serving_fallback: { model: 'claude-opus-5-5', provider: 'anthropic' }
  } as unknown as ModelOptionsResult)

  const { result } = renderHook(
    () =>
      useChatBarState({
        activeGatewayProfile: 'default',
        activeSessionId: 'sid',
        currentModel: 'gpt-6.3-astra',
        currentProvider: 'custom',
        gateway: null,
        gatewayOpen: true
      }),
    {
      wrapper: ({ children }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>
    }
  )

  expect(result.current.model.servingFallback).toEqual({ model: 'claude-opus-5-5', provider: 'anthropic' })
})
