import json
from copy import deepcopy
from types import SimpleNamespace

import pytest

from scripts.cep02_verify_branch_protection import GATES, audit, verify


def fixture(approvals=0):
    return {'protected': True}, {
        'enforce_admins': {'enabled': True},
        'allow_force_pushes': {'enabled': False},
        'allow_deletions': {'enabled': False},
        'required_conversation_resolution': {'enabled': True},
        'required_status_checks': {'strict': True, 'contexts': sorted(GATES)},
        'required_pull_request_reviews': {
            'required_approving_review_count': approvals,
            'dismiss_stale_reviews': True,
            'require_code_owner_reviews': approvals > 0,
            'require_last_push_approval': False,
            'bypass_pull_request_allowances': {'users': [], 'teams': [], 'apps': []},
        },
    }


@pytest.mark.parametrize('count', [0, 1])
def test_valid_snapshot(count):
    assert verify(*fixture(count), count) == []


@pytest.mark.parametrize('field,value', [
    ('enforce_admins', {'enabled': False}),
    ('enforce_admins', None),
    ('allow_force_pushes', {'enabled': True}),
    ('allow_force_pushes', {}),
    ('allow_deletions', {'enabled': True}),
    ('allow_deletions', {'enabled': 0}),
    ('required_conversation_resolution', {'enabled': False}),
    ('required_status_checks', None),
    ('required_status_checks', {'strict': False, 'contexts': sorted(GATES)}),
    ('required_status_checks', {'strict': True, 'contexts': sorted(GATES)[:-1]}),
    ('required_status_checks', {'strict': True, 'contexts': 'invalid'}),
    ('required_pull_request_reviews', None),
])
def test_fail_closed_controls(field, value):
    b, p = fixture()
    p[field] = value
    assert verify(b, p, 0)


@pytest.mark.parametrize('field,value', [
    ('required_approving_review_count', 1),
    ('required_approving_review_count', False),
    ('dismiss_stale_reviews', False),
    ('require_code_owner_reviews', True),
    ('require_last_push_approval', True),
    ('bypass_pull_request_allowances', {'users': [{'login': 'test'}]}),
    ('bypass_pull_request_allowances', {'apps': None}),
])
def test_review_discrepancy(field, value):
    b, p = fixture()
    p['required_pull_request_reviews'][field] = value
    assert verify(b, p, 0)


def test_unprotected():
    _, p = fixture()
    assert verify({'protected': False}, p, 0)


def test_only_get_requests():
    calls = []
    responses = iter(fixture())

    def runner(args, **kwargs):
        calls.append(args)
        return SimpleNamespace(returncode=0, stdout=json.dumps(next(responses)))

    assert audit('owner/repo', 'release/test', 0, runner) == []
    assert calls == [
        ['gh', 'api', '--method', 'GET', 'repos/owner/repo/branches/release%2Ftest'],
        ['gh', 'api', '--method', 'GET', 'repos/owner/repo/branches/release%2Ftest/protection'],
    ]


@pytest.mark.parametrize('failure_at', [0, 1])
def test_get_failure(failure_at):
    calls = []
    responses = list(fixture())

    def runner(args, **kwargs):
        index = len(calls)
        calls.append(args)
        return SimpleNamespace(returncode=1 if index == failure_at else 0,
                               stdout=json.dumps(responses[index]))

    with pytest.raises(RuntimeError):
        audit('owner/repo', 'main', 0, runner)
    assert len(calls) == failure_at + 1


@pytest.mark.parametrize('body', ['[]', 'not-json'])
def test_malformed_response(body):
    def runner(args, **kwargs):
        return SimpleNamespace(returncode=0, stdout=body)
    with pytest.raises(ValueError):
        audit('owner/repo', 'main', 0, runner)


def test_stricter_extra_gate_preserved():
    b, p = deepcopy(fixture())
    p['required_status_checks']['contexts'].append('Extra gate')
    assert verify(b, p, 0) == []
