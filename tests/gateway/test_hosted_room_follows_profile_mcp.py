"""A hosted room member's session follows its profile's current MCP servers on the next turn."""


def _room_policy(hosted_owner, monkeypatch, config):
    from gateway import run
    from gateway.config import Platform
    from gateway.session_hosted_rpc import HostedRoomAuthorityRPC
    from gateway.session_local_recovery import local_adapter_map

    authority, loop, principal, _ = hosted_owner
    monkeypatch.setattr(run, '_load_gateway_config', lambda *args, **kwargs: config)
    rpc = HostedRoomAuthorityRPC(authority, loop, room_id='room', member_id='one', profile='default',
                                 principal=principal, authorize=lambda *args: True)
    sid = rpc.create(profile='default', title='Group: room', source='bot_room')['session_id']
    return local_adapter_map(authority)[Platform.LOCAL].policies[sid]


def _turn_view(policy, authority):
    from gateway.session_policy import profile_read_scope
    with profile_read_scope(policy, authority, for_turn=True):
        config = policy.config(authority, secrets=False)
        return config, policy.current_toolsets(config)


def test_room_member_session_picks_up_mcp_servers_added_after_room_creation(hosted_owner, monkeypatch):
    authority = hosted_owner[0]
    config = {'model': {'default': 'fixture'}, 'platform_toolsets': {'cli': ['hermes-cli']}}
    policy = _room_policy(hosted_owner, monkeypatch, config)
    before, toolsets = _turn_view(policy, authority)
    assert 'shop' not in (before.get('mcp_servers') or {})
    assert 'shop' not in toolsets

    config['mcp_servers'] = {'shop': {'command': 'hermes-mcp-shop', 'args': []}}
    after, toolsets = _turn_view(policy, authority)
    assert set(after['mcp_servers']) == {'shop'}
    assert 'shop' in toolsets

    config['mcp_servers']['shop']['enabled'] = False
    _, toolsets = _turn_view(policy, authority)
    assert 'shop' not in toolsets
