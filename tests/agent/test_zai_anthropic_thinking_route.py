"""Z.AI / BigModel's Anthropic-compatible endpoints replay signed thinking blocks.

The same hosts also serve OpenAI-compatible endpoints, so the route rule is pinned to the
/anthropic path. Only the Anthropic Messages route keeps the signed blocks; the
OpenAI-compatible routes keep the generic third-party stripping policy.
"""

import pytest

from agent.anthropic_message_convert import _manage_thinking_signatures
from agent.anthropic_thinking_policy import anthropic_thinking_route, route_replays_prior_thinking

ZAI_ANTHROPIC_URLS = (
    "https://api.z.ai/api/anthropic",
    "https://api.z.ai/api/anthropic/v1",
    "https://open.bigmodel.cn/api/anthropic",
)


@pytest.mark.parametrize("url", ZAI_ANTHROPIC_URLS)
@pytest.mark.parametrize("model", ["glm-5.4", "glm-5.3", "glm-5.2"])
def test_zai_anthropic_endpoint_replays_signed_thinking(url, model):
    route = anthropic_thinking_route(url, model)
    assert route == "zai"
    assert route_replays_prior_thinking(route, model)


@pytest.mark.parametrize(
    "url",
    (
        "https://api.z.ai/api/paas/v4",
        "https://api.z.ai/api/coding/paas/v4",
        "https://open.bigmodel.cn/api/paas/v4",
    ),
)
def test_zai_openai_compatible_endpoint_stays_third_party(url):
    assert anthropic_thinking_route(url, "glm-5.4") == "third_party"


def test_zai_anthropic_converter_keeps_signed_thinking_block():
    msgs = [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": [
            {"type": "thinking", "thinking": "step 1", "signature": "sig_abc"},
            {"type": "tool_use", "id": "t1", "name": "read_file", "input": {}},
        ]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]},
    ]
    _manage_thinking_signatures(msgs, "https://api.z.ai/api/anthropic", "glm-5.4")
    assert [block["type"] for block in msgs[1]["content"]] == ["thinking", "tool_use"]
