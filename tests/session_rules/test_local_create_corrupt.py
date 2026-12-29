"""A corrupt persisted create receipt is refused as a different request, never a raw JSONDecodeError."""
from session_rules.local_create import refused_retry_detail, same_create_request

VALID = '{"text": "hi", "route": "r"}'


def test_corrupt_saved_request_is_not_the_same_request():
    assert same_create_request('{bad', VALID) is False
    assert same_create_request('[]', VALID) is False


def test_corrupt_saved_request_yields_a_controlled_refusal_detail():
    detail = refused_retry_detail({'request_json': '{bad'}, VALID, {})
    assert detail == 'a resumed request_id must carry the same frozen request; changed: request'


def test_valid_saved_request_still_matches():
    assert same_create_request(VALID, VALID) is True
    assert refused_retry_detail({'request_json': VALID}, '{"text": "bye", "route": "r"}', {}) == (
        'a resumed request_id must carry the same frozen request; changed: text'
    )
