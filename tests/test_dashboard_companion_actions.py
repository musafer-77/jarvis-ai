from __future__ import annotations

from jarvis_ext.ui.approvals import (
    ApprovalActionDisabledError,
    ApprovalActionError,
)
from jarvis_ext.ui.companion_actions import (
    CompanionActionDisabledError,
    CompanionActionError,
)
from jarvis_ext.ui.memory import (
    MemoryActionDisabledError,
    MemoryActionError,
)
from jarvis_ext.ui.permissions import (
    PermissionActionDisabledError,
    PermissionActionError,
)
from jarvis_ext.ui.transcripts import (
    TranscriptActionDisabledError,
    TranscriptActionError,
)


def test_domain_action_errors_remain_distinct() -> None:
    bases = (
        MemoryActionError,
        TranscriptActionError,
        ApprovalActionError,
        PermissionActionError,
    )
    disabled = (
        MemoryActionDisabledError,
        TranscriptActionDisabledError,
        ApprovalActionDisabledError,
        PermissionActionDisabledError,
    )
    assert len({id(cls) for cls in bases}) == len(bases)
    assert len({id(cls) for cls in disabled}) == len(disabled)
    assert all(issubclass(cls, CompanionActionError) for cls in bases)
    assert all(
        issubclass(cls, CompanionActionDisabledError) for cls in disabled
    )
    sample = MemoryActionDisabledError("disabled")
    assert isinstance(sample, MemoryActionError)
    assert isinstance(sample, CompanionActionDisabledError)
    assert not isinstance(sample, TranscriptActionError)
    assert not isinstance(sample, ApprovalActionError)
    assert not isinstance(sample, PermissionActionError)
    assert MemoryActionDisabledError.__name__ == "MemoryActionDisabledError"
    assert (
        MemoryActionDisabledError.__module__ == "jarvis_ext.ui.memory"
    )
