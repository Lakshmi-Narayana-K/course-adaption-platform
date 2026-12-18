import os


def _env_bool(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


# Release D cutover (v1.0.0): CSI signs off Platform Admin migration (#37), then set
# BATCH_SEMESTER_ENABLED=1. Until then VP-D1…D3 tests stay skipped in test_version_pinning.
BATCH_SEMESTER_ENABLED = _env_bool("BATCH_SEMESTER_ENABLED", False)