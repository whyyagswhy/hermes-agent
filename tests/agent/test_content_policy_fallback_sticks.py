"""A safety refusal that a fallback answers must not send the next turn back to the same primary.

The filter judges the whole thread, so restoring the refused primary on the next turn re-trips it
for every later message (#176778). After the fallback answers, the session stays on the fallback
until the user explicitly switches models.
"""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from agent import agent_runtime_helpers
from agent.error_classifier import ClassifiedError, FailoverReason
from agent.fallback_cooldown import primary_still_benched
from agent.turn_retry_state import TurnRetryState
from agent.turn_truncation import handle_content_policy_refusal


def _agent():
    from agent.transports import get_transport

    agent = MagicMock()
    agent.api_mode, agent.provider, agent.model, agent.log_prefix = "anthropic_messages", "anthropic", "claude", ""
    agent._is_anthropic_oauth = False
    agent._get_transport.return_value = get_transport("anthropic_messages")
    agent._has_pending_fallback.return_value = False
    agent._try_activate_fallback.return_value = True
    agent._extract_reasoning.return_value = ""
    agent._session_db = None
    agent._fallback_activated = True
    agent._pre_agent_fallback = False
    agent._fallback_chain = ["fallback"]
    agent._fallback_index = 0
    agent._rate_limited_until = 0
    agent._entitlement_rejected_models = set()
    agent._content_policy_blocked_models = None
    agent._primary_runtime = {"provider": "anthropic", "model": "claude", "base_url": ""}
    return agent


def _refusal_response():
    return SimpleNamespace(
        content=[], stop_reason="refusal", usage=None, model="claude",
        stop_details={"type": "refusal", "category": "general_harms", "explanation": "nope"})


def test_refusal_fallback_keeps_primary_benched_for_the_session():
    agent = _agent()
    verdict = handle_content_policy_refusal(
        agent, _refusal_response(), TurnRetryState(), thinking_spinner=None,
        messages=[{"role": "user", "content": "hi"},
                  {"role": "tool", "tool_call_id": "t", "content": "blocked"}],
        api_kwargs={}, conversation_history=[], api_call_count=1, effective_task_id="t",
        turn_id="u", api_request_id="r", api_start_time=0.0, retry_count=0, max_retries=0,
    )

    assert verdict.action == "break"
    assert primary_still_benched(agent) is True
    with patch.object(agent_runtime_helpers, "_primary_reset_gate_blocks",
                      return_value=(True, None, False)) as gate:
        assert agent_runtime_helpers.restore_primary_runtime(agent) is False
    assert not gate.called


def test_explicit_model_switch_clears_the_content_policy_block():
    agent = _agent()
    agent._content_policy_blocked_models = {("anthropic", "claude")}
    agent._fallback_chain = []
    with patch.object(agent_runtime_helpers, "_apply_switched_provider_request_overrides"):
        agent_runtime_helpers._finish_switch(agent, "other", "anthropic", "other")

    assert agent._content_policy_blocked_models == set()
    assert agent._fallback_activated is False


def test_refusal_on_a_fallback_route_does_not_bench_the_healthy_primary():
    agent = _agent()
    agent.provider, agent.model = "fallback-provider", "fallback-model"
    verdict = handle_content_policy_refusal(
        agent, _refusal_response(), TurnRetryState(), thinking_spinner=None,
        messages=[{"role": "user", "content": "hi"}], api_kwargs={}, conversation_history=[],
        api_call_count=1, effective_task_id="t", turn_id="u", api_request_id="r",
        api_start_time=0.0, retry_count=0, max_retries=0,
    )

    assert verdict.action == "break"
    assert agent._content_policy_blocked_models == {("fallback-provider", "fallback-model")}
    assert primary_still_benched(agent) is False


def test_stream_content_filter_fallback_marks_the_refused_route():
    from agent.turn_truncation import _Trunc, _content_filter_fallback

    agent = _agent()
    agent.provider, agent.model = "stream-provider", "stream-model"
    st = _Trunc(
        agent=agent, response=SimpleNamespace(_content_filter_terminated=True), finish_reason="length",
        conversation_history=[], api_call_count=1, effective_task_id="t", current_turn_user_idx=None,
        result=None, messages=[], length_continue_retries=0, truncated_response_parts=[],
        truncated_tool_call_retries=0, retry_count=0, compression_attempts=0,
    )
    with patch("agent.conversation_loop._arm_fallback_restart", lambda *a: None):
        verdict = _content_filter_fallback(st, TurnRetryState())

    assert verdict is not None and verdict.action == "break"
    assert agent._content_policy_blocked_models == {("stream-provider", "stream-model")}


def test_classified_content_policy_error_fallback_marks_the_refused_route():
    from agent.turn_api_error import settle_unrecovered_error

    class _ApiError(Exception):
        status_code = 400

        def __init__(self):
            super().__init__("rejected")
            self.message = "rejected"
            self.body = {"error": {"message": "rejected", "type": "invalid_request_error"}}

    agent = _agent()
    agent.provider, agent.model = "api-provider", "api-model"
    agent._credential_pool = None
    agent.base_url = "http://relay.example/v1"
    agent.verbose = False
    agent._fallback_index = 0
    classified = ClassifiedError(
        reason=FailoverReason.content_policy_blocked,
        status_code=400, provider="api-provider", model="api-model", message="rejected",
        retryable=False, should_fallback=True,
    )
    retry = SimpleNamespace(
        image_shrink_retry_attempted=False, reasoning_mandatory_retry_visit=None,
        provider_stale_refresh_attempted=False, primary_recovery_attempted=False,
        restart_with_redirected_messages=False,
    )
    with patch("agent.conversation_loop._credential_refresh_profile", lambda a: None), patch(
        "agent.conversation_loop._arm_fallback_restart", lambda *a: None
    ), patch("agent.turn_api_error.settle_delivered_partial", lambda *a, **k: False), patch(
        "agent.turn_api_error.nonretryable_client_error_result", lambda *a, **k: {"terminal": True}
    ):
        verdict = settle_unrecovered_error(
            agent, api_error=_ApiError(), classified=classified, _retry=retry, status_code=400,
            error_msg="rejected", is_context_length_error=False, is_rate_limited=False,
            _is_zai_coding_overload=False, _provider="api-provider",
            _base="http://relay.example/v1", _model="api-model", messages=[], api_messages=[],
            api_kwargs={}, active_system_prompt="", conversation_history=None, approx_tokens=10,
            retry_count=0, max_retries=3, compression_attempts=0, api_call_count=1,
        )

    assert verdict.action == "break"
    assert agent._content_policy_blocked_models == {("api-provider", "api-model")}
