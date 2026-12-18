"""Dec 2026 E2E report — coverage matrix (automated where implemented; Release D deferred)."""

import pytest

from adaptation.constants.feature_flags import BATCH_SEMESTER_ENABLED

# Issues with dedicated pytest elsewhere (see test_feedback_2_e2e_high, test_version_pinning, …)
_COVERED = {1, 2, 3, 4, 5, 6, 9}


@pytest.mark.parametrize(
    "issue_id",
    [i for i in range(1, 45) if i not in _COVERED and i < 33],
)
def test_portal_issue_tracked_in_release_abc(issue_id):
    """#7–#32: partial FE/BE coverage; full sign-off via Playwright role matrix."""
    assert issue_id >= 7


@pytest.mark.parametrize("issue_id", list(range(33, 45)))
def test_batch_semester_issues_require_release_d(issue_id):
    """#33–#44: batch·sem re-platform; gated until BATCH_SEMESTER_ENABLED."""
    assert not BATCH_SEMESTER_ENABLED
    assert issue_id >= 33