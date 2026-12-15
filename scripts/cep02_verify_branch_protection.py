"""Read-only CEP-02 candidate: verify classic GitHub branch protection.

No PUT/PATCH/DELETE, no inference about rulesets or independent review.
A report is a snapshot of returned settings, not proof of operational enforcement.
"""
import argparse
import json
import re
import subprocess
from urllib.parse import quote

GATES = frozenset({
    'CI required gate', 'Security required gate', 'MQL5 required gate',
    'Reproducibility required gate',
})


def verify(branch, protection, approvals):
    """Return explicit discrepancies; missing or malformed fields fail closed."""
    errors = []

    def expect(label, actual, expected):
        if type(actual) is not type(expected) or actual != expected:
            errors.append(label)

    def obj(value):
        return value if isinstance(value, dict) else {}

    b, p = obj(branch), obj(protection)
    expect('branch.protected', b.get('protected'), True)
    for field, expected in (
        ('enforce_admins', True), ('allow_force_pushes', False),
        ('allow_deletions', False), ('required_conversation_resolution', True),
    ):
        expect(field + '.enabled', obj(p.get(field)).get('enabled'), expected)
    status = obj(p.get('required_status_checks'))
    expect('required_status_checks.strict', status.get('strict'), True)
    contexts = status.get('contexts')
    if not isinstance(contexts, list) or not all(isinstance(x, str) for x in contexts):
        errors.append('required_status_checks.contexts malformed or absent')
    elif not GATES.issubset(contexts):
        errors.append('missing required gates: ' + ', '.join(sorted(GATES - set(contexts))))
    reviews = p.get('required_pull_request_reviews')
    if not isinstance(reviews, dict):
        errors.append('required_pull_request_reviews missing or malformed')
    reviews = obj(reviews)
    expect('required_approving_review_count', reviews.get('required_approving_review_count'), approvals)
    expect('dismiss_stale_reviews', reviews.get('dismiss_stale_reviews'), True)
    expect('require_code_owner_reviews', reviews.get('require_code_owner_reviews'), approvals > 0)
    expect('require_last_push_approval', reviews.get('require_last_push_approval'), False)
    # Classic bypass allowances, if present, must contain explicit empty lists.
    # An omitted/null container is accepted as no configured allowances, not proof
    # of ruleset or other bypass policy.
    bypass = reviews.get('bypass_pull_request_allowances')
    if bypass is not None:
        if not isinstance(bypass, dict) or any(
            key not in {'users', 'teams', 'apps'} or not isinstance(value, list) or value
            for key, value in bypass.items()
        ):
            errors.append('pull request bypass allowances nonempty or malformed')
    return errors


def get_json(path, runner=subprocess.run):
    result = runner(['gh', 'api', '--method', 'GET', path], capture_output=True,
                    text=True, timeout=30, check=False)
    if result.returncode != 0:
        raise RuntimeError('GitHub GET failed; protection not verified')
    data = json.loads(result.stdout)
    if not isinstance(data, dict):
        raise ValueError('GitHub response must be a JSON object')
    return data


def audit(repository, branch, approvals, runner=subprocess.run):
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository):
        raise ValueError('Invalid repository name')
    if not branch or type(approvals) is not int or not 0 <= approvals <= 6:
        raise ValueError('Invalid branch or explicit approval count')
    path = f'repos/{repository}/branches/{quote(branch, safe="")}'
    return verify(get_json(path, runner), get_json(path + '/protection', runner), approvals)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repository', default='VladPhil92/Golden-Trade-X')
    parser.add_argument('--branch', default='main')
    parser.add_argument('--approvals', type=int, choices=range(7), required=True,
                        help='Explicit owner-selected comparison policy; no settings changed')
    args = parser.parse_args()
    try:
        errors = audit(args.repository, args.branch, args.approvals)
    except (OSError, subprocess.SubprocessError, ValueError, RuntimeError) as exc:
        print(json.dumps({'status': 'UNVERIFIED', 'reason': type(exc).__name__}))
        return 2
    print(json.dumps({'status': 'MISMATCH' if errors else 'CLASSIC_SETTINGS_MATCH',
                      'errors': errors, 'rulesets_verified': False,
                      'independent_review_verified': False}, indent=2))
    return 1 if errors else 0


if __name__ == '__main__':
    raise SystemExit(main())
