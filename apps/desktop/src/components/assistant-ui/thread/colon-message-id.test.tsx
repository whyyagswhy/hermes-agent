import { AssistantRuntimeProvider, type ThreadMessage, useExternalStoreRuntime } from '@assistant-ui/react'
import { cleanup, render } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'

import { stubThreadEnvironment } from '../test-utils'

import { Thread } from '.'

stubThreadEnvironment()

afterEach(cleanup)

function Harness({ message }: { message: ThreadMessage }) {
  const runtime = useExternalStoreRuntime<ThreadMessage>({
    messages: [message],
    isRunning: false,
    onNew: async () => {}
  })

  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <Thread />
    </AssistantRuntimeProvider>
  )
}

it('renders a standalone assistant row whose id contains colons', () => {
  // `rearmBlockingToolCall` seeds a synthetic clarify row under
  // `live-tool:clarify-message:<n>`; grouping used to split that id at its first
  // colon, so the row looked up a message that did not exist and nothing painted.
  const message = {
    id: 'live-tool:clarify-message:1',
    role: 'assistant',
    content: [{ type: 'text', text: 'clarify row' }],
    status: { type: 'running' },
    createdAt: new Date('2026-05-01T00:00:00.000Z'),
    metadata: { custom: {} }
  } as unknown as ThreadMessage

  const { container } = render(<Harness message={message} />)

  expect(container.textContent).toContain('clarify row')
})
