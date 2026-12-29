"""A Mobile photo pick that arrives through ``file.attach`` must reach the model as an image.

Mobile sends picked photos through the generic ``file.attach`` path, which staged them as plain
text references (``@file:`` and an Attached Context block) so the main model never received the
pixels. The gateway now stages such an image under the image path and queues it for the next
plain submit, like ``image.attach_bytes``.
"""
import base64
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from gateway.config import Platform
from gateway.session_authority import LiveSession, SessionAuthority
from gateway.session_controls import AuthorityConnection
from persistence_assembly import open_persistence, profile_scope
from tests.fixtures.storage_holder import raw_holder
from tests.fixtures.storage_seed import seed_session
from tests.gateway.fixtures.storage_handles import storage_handle

PNG = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Wl2nL8AAAAASUVORK5CYII=')


def _make_authority(home, db, monkeypatch):
    seed_session(db, 's', 'gui')
    authority = SessionAuthority(
        SimpleNamespace(_draining=False),
        profile_id=str(home),
        instance_id='current',
        epoch=db.runtime.begin_epoch(instance_id='current'),
        persistence=storage_handle(home),
    )
    monkeypatch.setattr(authority, '_schedule', lambda ref: None)
    return authority


def _attach_connection(authority, *, session_id='s'):
    conn = AuthorityConnection(
        authority, SimpleNamespace(write=lambda frame: None), {'user_id': 'owner'})
    live = authority.sessions.get(session_id)
    if live is None:
        live = authority.sessions[session_id] = LiveSession(
            SimpleNamespace(platform=Platform.LOCAL, user_id=conn.actor.subject), 'route')
    conn.subscriptions[session_id] = 'viewer-1'
    live.subscribers['viewer-1'] = conn.actor
    return conn


def _admission_payload(db, request_id):
    with raw_holder(db)._read_ctx() as conn:
        row = conn.execute(
            'SELECT payload_json FROM session_admissions WHERE request_id=?', (request_id,),
        ).fetchone()
    assert row is not None, f'no admission found for request_id={request_id!r}'
    return json.loads(row[0])


@pytest.fixture
def policy(tmp_path, monkeypatch):
    from gateway import session_policy
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    monkeypatch.setattr(session_policy, 'policy_for_source',
                        lambda runner, source: SimpleNamespace(cwd=str(workspace)))
    return workspace


@pytest.mark.asyncio
async def test_file_attach_image_is_admitted_as_image_media(tmp_path, monkeypatch, policy):
    home = tmp_path / 'owner'
    home.mkdir()
    monkeypatch.setenv('HERMES_HOME', str(home))
    with open_persistence(profile_scope(home=home)) as db:
        authority = _make_authority(home, db, monkeypatch)
        owner = _attach_connection(authority)
        attached = await owner.dispatch({'id': 1, 'method': 'file.attach', 'params': {
            'session_id': 's', 'name': 'photo.png',
            'data_url': 'data:image/png;base64,' + base64.b64encode(PNG).decode()}})
        assert 'result' in attached, attached
        result = attached['result']
        assert result['ref_text'].startswith('@image:'), result
        image_path = Path(result['path'])
        assert image_path.read_bytes() == PNG
        # The generic attachment copy does not linger beside the staged image.
        assert not (home / 'attachments' / 'photo.png').exists()

        submitted = await owner.dispatch({'id': 2, 'method': 'prompt.submit', 'params': {
            'session_id': 's', 'submission_id': 'photo-1',
            'text': f'What is in this screenshot?\n{result["ref_text"]}'}})
        assert 'result' in submitted, submitted
        payload = _admission_payload(db, 'photo-1')
        assert payload['attachments_v1']['media_types'] == ['image/png'], payload
        assert Path(payload['attachments_v1']['media'][0]['path']).read_bytes() == PNG
        await owner.close()


@pytest.mark.asyncio
async def test_file_attach_document_stays_a_file_ref(tmp_path, monkeypatch, policy):
    home = tmp_path / 'owner'
    home.mkdir()
    monkeypatch.setenv('HERMES_HOME', str(home))
    with open_persistence(profile_scope(home=home)) as db:
        authority = _make_authority(home, db, monkeypatch)
        owner = _attach_connection(authority)
        attached = await owner.dispatch({'id': 1, 'method': 'file.attach', 'params': {
            'session_id': 's', 'name': 'notes.txt',
            'data_url': 'data:text/plain;base64,' + base64.b64encode(b'hello').decode()}})
        assert 'result' in attached, attached
        assert attached['result']['ref_text'].startswith('@file:'), attached
        assert not owner.staged_images.get('s')
        await owner.close()
