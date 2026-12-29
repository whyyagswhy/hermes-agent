// @vitest-environment jsdom
import { renderHook, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'

const { syncPortalAgentProjects } = vi.hoisted(() => ({ syncPortalAgentProjects: vi.fn(async () => {}) }))

vi.mock('@/store/portal-projects-sync', () => ({ syncPortalAgentProjects }))

import { useSyncPortalBackendProjects } from './use-sync-portal-backend-projects'

beforeEach(() => {
  syncPortalAgentProjects.mockClear()
})

it('does not sync the default agent while the active profile is unresolved', () => {
  renderHook(() => useSyncPortalBackendProjects('open', [], new Map(), null, ''))

  expect(syncPortalAgentProjects).not.toHaveBeenCalled()
})

it('syncs the resolved active profile', async () => {
  renderHook(() => useSyncPortalBackendProjects('open', [], new Map(), null, 'beta'))

  await waitFor(() =>
    expect(syncPortalAgentProjects).toHaveBeenCalledWith({ connectionId: null, profile: 'beta' })
  )
})
