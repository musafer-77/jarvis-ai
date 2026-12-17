"""Deterministic companion approval policy and permission memory."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Literal, Mapping

ApprovalTier = Literal["trivial", "low", "medium", "high"]
APPROVAL_TIERS: tuple[ApprovalTier, ...] = (
    "trivial",
    "low",
    "medium",
    "high",
)
PolicyOutcome = Literal["allow", "ask", "deny"]
PermissionDecision = Literal["allow", "deny"]
_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$")
_MAX_ACTION_TYPE = 64
_MAX_PERMISSION_KEY = 128


def validate_action_type(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("action_type must be a non-empty string.")
    cleaned = value.strip()
    if len(cleaned) > _MAX_ACTION_TYPE or not _IDENTIFIER.match(cleaned):
        raise ValueError("action_type contains unsupported characters.")
    return cleaned


def validate_permission_key(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("permission_key must be a non-empty string.")
    cleaned = value.strip()
    if len(cleaned) > _MAX_PERMISSION_KEY or not _IDENTIFIER.match(cleaned):
        raise ValueError("permission_key contains unsupported characters.")
    return cleaned


@dataclass(frozen=True, slots=True)
class ActionRequest:
    action_type: str
    permission_key: str
    summary: str
    payload: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        action_type = validate_action_type(self.action_type)
        permission_key = validate_permission_key(self.permission_key)
        if not isinstance(self.summary, str) or not self.summary.strip():
            raise ValueError("action summary must be a non-empty string.")
        if not isinstance(self.payload, Mapping):
            raise ValueError("action payload must be a mapping.")
        object.__setattr__(self, "action_type", action_type)
        object.__setattr__(self, "permission_key", permission_key)
        object.__setattr__(self, "payload", dict(self.payload))


@dataclass(frozen=True, slots=True)
class PermissionMemory:
    permission_key: str
    action_type: str
    tier: ApprovalTier
    decision: PermissionDecision
    updated_at: str

    def __post_init__(self) -> None:
        validate_permission_key(self.permission_key)
        validate_action_type(self.action_type)
        if self.tier not in APPROVAL_TIERS:
            raise ValueError("permission tier is invalid.")
        if self.decision not in ("allow", "deny"):
            raise ValueError("permission decision is invalid.")
        if not isinstance(self.updated_at, str) or not self.updated_at:
            raise ValueError("permission updated_at is required.")

    def to_dict(self) -> dict[str, object]:
        return {
            "permission_key": self.permission_key,
            "action_type": self.action_type,
            "tier": self.tier,
            "decision": self.decision,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True, slots=True)
class PolicyDecision:
    outcome: PolicyOutcome
    tier: ApprovalTier | None
    reason: str

    def to_dict(self) -> dict[str, object]:
        return {
            "outcome": self.outcome,
            "tier": self.tier,
            "reason": self.reason,
        }


class CompanionPolicy:
    def __init__(
        self,
        allowlist: Mapping[str, str] | None = None,
        *,
        enabled: bool = False,
    ) -> None:
        if not isinstance(enabled, bool):
            raise ValueError("enabled must be a boolean.")
        entries: dict[str, ApprovalTier] = {}
        for raw_type, raw_tier in (allowlist or {}).items():
            action_type = validate_action_type(raw_type)
            if (
                not isinstance(raw_tier, str)
                or raw_tier not in APPROVAL_TIERS
            ):
                raise ValueError(
                    f"tier for {action_type} must be trivial, low, medium or high."
                )
            entries[action_type] = raw_tier  # type: ignore[assignment]
        self.enabled = enabled
        self.allowlist: Mapping[str, ApprovalTier] = MappingProxyType(entries)

    @property
    def allowlisted_count(self) -> int:
        return len(self.allowlist)

    def tier_for(self, action_type: str) -> ApprovalTier | None:
        return self.allowlist.get(action_type.strip())

    def evaluate(
        self,
        request: ActionRequest,
        *,
        memory: PermissionMemory | None = None,
    ) -> PolicyDecision:
        if not self.enabled:
            return PolicyDecision(
                outcome="deny",
                tier=None,
                reason="companion is disabled.",
            )
        tier = self.allowlist.get(request.action_type)
        if tier is None:
            return PolicyDecision(
                outcome="deny",
                tier=None,
                reason="action type is not allowlisted.",
            )
        if tier == "trivial":
            return PolicyDecision(
                outcome="allow",
                tier=tier,
                reason="trivial action is enabled and allowlisted.",
            )
        if tier == "high":
            return PolicyDecision(
                outcome="ask",
                tier=tier,
                reason="high tier actions always require explicit approval.",
            )
        if memory is not None and self._memory_matches(request, tier, memory):
            if memory.decision == "allow":
                return PolicyDecision(
                    outcome="allow",
                    tier=tier,
                    reason="remembered approval.",
                )
            return PolicyDecision(
                outcome="deny",
                tier=tier,
                reason="remembered denial.",
            )
        return PolicyDecision(
            outcome="ask",
            tier=tier,
            reason=f"{tier} tier action requires approval.",
        )

    @staticmethod
    def rememberable(tier: ApprovalTier | None) -> bool:
        return tier in ("low", "medium")

    @staticmethod
    def _memory_matches(
        request: ActionRequest,
        tier: ApprovalTier,
        memory: PermissionMemory,
    ) -> bool:
        return (
            memory.permission_key == request.permission_key
            and memory.action_type == request.action_type
            and memory.tier == tier
        )


__all__ = [
    "APPROVAL_TIERS",
    "ActionRequest",
    "ApprovalTier",
    "CompanionPolicy",
    "PermissionDecision",
    "PermissionMemory",
    "PolicyDecision",
    "PolicyOutcome",
    "validate_action_type",
    "validate_permission_key",
]
