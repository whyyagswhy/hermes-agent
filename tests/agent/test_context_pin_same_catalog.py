"""A ``model.context_length`` pin survives a sibling model on the same catalog window (#174910)."""

from types import SimpleNamespace

from agent.agent_init import _scope_context_length_to_default_runtime
from hermes_cli.route_identity import should_clear_context_pin

BASE_URL = "https://api.x.ai/v1"


def _config(default="grok-4.6", context_length=128000, provider="xai"):
    return {
        "model": {
            "default": default,
            "provider": provider,
            "context_length": context_length,
            "base_url": BASE_URL,
        }
    }


def _agent(model, provider="xai", base_url=BASE_URL):
    return SimpleNamespace(model=model, provider=provider, base_url=base_url)


def _scoped_pin(agent, config):
    return _scope_context_length_to_default_runtime(
        agent, config, config["model"], [], config["model"]["context_length"], agent.base_url
    )


def test_default_model_keeps_its_pin():
    config = _config()
    assert _scoped_pin(_agent("grok-4.6"), config) == 128000


def test_sibling_model_with_same_catalog_window_keeps_its_pin():
    config = _config()
    assert _scoped_pin(_agent("grok-4.7"), config) == 128000


def test_model_with_different_catalog_window_drops_the_pin():
    config = _config()
    assert _scoped_pin(_agent("grok-4.20"), config) is None


def test_route_pin_decision_keeps_a_same_window_sibling():
    assert should_clear_context_pin("grok-4.6", "grok-4.7", BASE_URL, BASE_URL, "xai", "xai") is False
    assert should_clear_context_pin("grok-4.6", "grok-4.20", BASE_URL, BASE_URL, "xai", "xai") is True
    assert should_clear_context_pin("grok-4.6", "grok-4.7", BASE_URL, "https://api.other.example/v1", "xai", "xai") is True


def test_unrelated_models_with_the_same_window_do_not_share_a_pin():
    from hermes_cli.route_identity import same_catalog_window

    assert same_catalog_window("grok-4.6", "grok-4.7") is True
    assert same_catalog_window("xai/grok-4.6", "xai/grok-4.7") is True
    assert same_catalog_window("claude-opus-4.8", "deepseek-v4-pro") is False
    assert same_catalog_window("custom-a", "custom-b") is False


def test_configured_context_length_for_desktop_meter_keeps_a_same_window_sibling():
    from gateway.session_mutation_compress import _configured_context_length

    config = _config()
    assert _configured_context_length(config, "grok-4.7", "xai", BASE_URL, []) == 128000
    assert _configured_context_length(config, "grok-4.20", "xai", BASE_URL, []) is None
