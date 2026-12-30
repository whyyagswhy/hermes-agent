"""Regression tests for #179819 — BEDROCK_BASE_URL must override the runtime endpoint."""

import agent.bedrock_adapter as ba
import hermes_cli.runtime_provider as rp


def _resolve_with_isolated_bedrock(monkeypatch):
    monkeypatch.setattr(rp, "resolve_provider", lambda *a, **k: "bedrock")
    monkeypatch.setattr(rp, "_get_model_config", lambda: {"default": "amazon.nova-pro-v1:0"})
    monkeypatch.setattr("hermes_cli.config.load_config", lambda: {"bedrock": {}})
    monkeypatch.setattr(ba, "has_aws_credentials", lambda *_a, **_kw: True)
    monkeypatch.setattr(ba, "resolve_aws_auth_env_var", lambda: "AWS_PROFILE")
    monkeypatch.setattr(ba, "resolve_bedrock_region", lambda: "eu-north-1")
    return rp.resolve_runtime_provider(requested="bedrock")


def test_bedrock_runtime_uses_regional_endpoint_by_default(monkeypatch):
    monkeypatch.delenv("BEDROCK_BASE_URL", raising=False)

    resolved = _resolve_with_isolated_bedrock(monkeypatch)

    assert resolved["base_url"] == "https://bedrock-runtime.eu-north-1.amazonaws.com"


def test_bedrock_runtime_honors_BEDROCK_BASE_URL(monkeypatch):
    monkeypatch.setenv("BEDROCK_BASE_URL", "http://127.0.0.1:18744/bedrock/api/")

    resolved = _resolve_with_isolated_bedrock(monkeypatch)

    assert resolved["base_url"] == "http://127.0.0.1:18744/bedrock/api"


def test_bedrock_preview_honors_BEDROCK_BASE_URL(monkeypatch):
    from hermes_cli.runtime_provider_backends import preview_base_url

    monkeypatch.setenv("BEDROCK_BASE_URL", "http://127.0.0.1:18744/bedrock/api/")
    config = {"bedrock": {}, "model": {"provider": "bedrock", "default": "amazon.nova-pro-v1:0"}}
    monkeypatch.setattr(rp, "resolve_provider", lambda *a, **k: "bedrock")
    monkeypatch.setattr(rp, "_get_model_config", lambda: config["model"])
    monkeypatch.setattr("hermes_cli.config.load_config", lambda: config)

    assert preview_base_url("bedrock", "amazon.nova-pro-v1:0", config) == "http://127.0.0.1:18744/bedrock/api"
