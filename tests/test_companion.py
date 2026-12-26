from __future__ import annotations

import json
import sqlite3
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from jarvis_ext import __main__ as cli
from jarvis_ext.companion import (
    ActionRequest,
    ApprovalStore,
    CompanionConfig,
    CompanionError,
    CompanionPolicy,
    CompanionService,
    LocalVoice,
    MAX_ACTION_ID,
    PermissionMemory,
    VoiceError,
    default_companion_path,
    load_companion_config,
    render_pending,
    render_permissions,
    render_status,
)
from jarvis_ext.companion import approvals as companion_approvals
from jarvis_ext.companion.approvals import MAX_PAYLOAD_BYTES

NOW = datetime(2026, 12, 17, 8, 0, tzinfo=timezone.utc)


class FakeClock:
    def __init__(self, value: datetime = NOW) -> None:
        self.value = value

    def __call__(self) -> datetime:
        return self.value

    def advance(self, *, hours: float = 0, minutes: float = 0) -> datetime:
        self.value = self.value + timedelta(hours=hours, minutes=minutes)
        return self.value


def _config(**overrides: object) -> CompanionConfig:
    values: dict[str, object] = {
        "enabled": True,
        "voice": False,
        "allowlist": (
            ("notify", "trivial"),
            ("draft_message", "low"),
            ("send_digest", "medium"),
            ("deploy", "high"),
        ),
    }
    values.update(overrides)
    return CompanionConfig(**values)  # type: ignore[arg-type]


def _request(
    action_type: str = "draft_message",
    *,
    key: str = "draft_message:digest",
    summary: str = "Draft the morning digest",
    payload: dict[str, object] | None = None,
) -> ActionRequest:
    return ActionRequest(
        action_type=action_type,
        permission_key=key,
        summary=summary,
        payload=payload or {"channel": "local"},
    )


def _service(
    clock: FakeClock,
    **overrides: object,
) -> CompanionService:
    return CompanionService(_config(**overrides), now=clock)


def test_config_defaults_to_disabled_and_profiles_match() -> None:
    root = Path(__file__).resolve().parents[1]
    base = load_companion_config(root / "config" / "jarvis.toml")
    bonsai = load_companion_config(root / "config" / "jarvis.bonsai.toml")
    assert base == bonsai
    assert base.enabled is False
    assert base.voice is False
    assert base.allowlist == ()
    assert base.tts_voice == ""
    assert base.tts_rate == 0


def test_config_loads_allowlist_and_validates(
    tmp_path: Path,
) -> None:
    path = tmp_path / "jarvis.toml"
    path.write_text(
        "[companion]\n"
        "enabled = true\n"
        "voice = true\n"
        "db_path = 'C:/tmp/companion.sqlite3'\n"
        "tts_voice = 'Microsoft Zira Desktop'\n"
        "tts_rate = -2\n"
        "[companion.allowlist]\n"
        "send_digest = 'medium'\n"
        "notify = 'trivial'\n",
        encoding="utf-8",
    )
    config = load_companion_config(path)
    assert config.enabled is True
    assert config.voice is True
    assert config.db_path == "C:/tmp/companion.sqlite3"
    assert config.tts_voice == "Microsoft Zira Desktop"
    assert config.tts_rate == -2
    assert config.allowlist == (
        ("notify", "trivial"),
        ("send_digest", "medium"),
    )

    bad_key = tmp_path / "bad-key.toml"
    bad_key.write_text("[companion]\nunknown = true\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown"):
        load_companion_config(bad_key)

    bad_rate = tmp_path / "bad-rate.toml"
    bad_rate.write_text(
        "[companion]\ntts_rate = 11\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="tts_rate"):
        load_companion_config(bad_rate)

    bad_tier = tmp_path / "bad-tier.toml"
    bad_tier.write_text(
        "[companion]\nenabled = true\n"
        "[companion.allowlist]\nnotify = 'critical'\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="tier"):
        load_companion_config(bad_tier)


def test_policy_default_deny_and_tiers() -> None:
    disabled = CompanionPolicy(
        {"notify": "trivial", "draft_message": "low"},
        enabled=False,
    )
    assert disabled.evaluate(_request("notify")).outcome == "deny"
    policy = CompanionPolicy(
        {
            "notify": "trivial",
            "draft_message": "low",
            "send_digest": "medium",
            "deploy": "high",
        },
        enabled=True,
    )
    assert policy.evaluate(_request("unknown")).outcome == "deny"
    trivial = policy.evaluate(_request("notify", key="notify:daily"))
    assert trivial.outcome == "allow"
    assert trivial.tier == "trivial"
    for action_type, key in (
        ("draft_message", "draft_message:digest"),
        ("send_digest", "send_digest:weekly"),
        ("deploy", "deploy:prod"),
    ):
        decision = policy.evaluate(_request(action_type, key=key))
        assert decision.outcome == "ask"
        assert decision.tier == policy.tier_for(action_type)

    memory = PermissionMemory(
        permission_key="draft_message:digest",
        action_type="draft_message",
        tier="low",
        decision="allow",
        updated_at="2026-12-17T08:00:00+00:00",
    )
    allowed = policy.evaluate(
        _request("draft_message"), memory=memory
    )
    assert allowed.outcome == "allow"
    denied_memory = PermissionMemory(
        permission_key="draft_message:digest",
        action_type="draft_message",
        tier="low",
        decision="deny",
        updated_at="2026-12-17T08:00:00+00:00",
    )
    assert (
        policy.evaluate(
            _request("draft_message"), memory=denied_memory
        ).outcome
        == "deny"
    )
    mismatched = PermissionMemory(
        permission_key="draft_message:other",
        action_type="draft_message",
        tier="low",
        decision="allow",
        updated_at="2026-12-17T08:00:00+00:00",
    )
    assert (
        policy.evaluate(
            _request("draft_message"), memory=mismatched
        ).outcome
        == "ask"
    )
    high_memory = PermissionMemory(
        permission_key="deploy:prod",
        action_type="deploy",
        tier="high",
        decision="allow",
        updated_at="2026-12-17T08:00:00+00:00",
    )
    assert (
        policy.evaluate(
            _request("deploy", key="deploy:prod"), memory=high_memory
        ).outcome
        == "ask"
    )


def test_submit_is_default_off_and_persists_only_asks(
    tmp_path: Path,
) -> None:
    path = tmp_path / "companion.sqlite3"
    disabled = CompanionService(
        CompanionConfig(allowlist=(("draft_message", "low"),)),
        store=ApprovalStore(path),
        now=FakeClock(),
    )
    result = disabled.submit(_request())
    assert result.decision.outcome == "deny"
    assert result.action is None
    assert not path.exists()

    clock = FakeClock()
    service = CompanionService(
        _config(),
        store=ApprovalStore(path),
        now=clock,
    )
    allowed = service.submit(_request("notify", key="notify:daily"))
    assert allowed.decision.outcome == "allow"
    assert allowed.action is None
    assert not path.exists()

    missing = service.submit(_request("unknown", key="unknown:one"))
    assert missing.decision.outcome == "deny"
    assert missing.action is None
    assert not path.exists()

    pending = service.submit(_request())
    assert pending.decision.outcome == "ask"
    assert pending.action is not None
    assert pending.action.status == "pending"
    assert pending.action.tier == "low"
    assert path.exists()
    assert service.submit(_request("deploy", key="deploy:prod")).action is not None
    assert len(service.pending()) == 2


def test_remembered_allow_and_deny_short_circuit_low_and_medium(
    tmp_path: Path,
) -> None:
    path = tmp_path / "companion.sqlite3"
    clock = FakeClock()
    service = CompanionService(
        _config(),
        store=ApprovalStore(path),
        now=clock,
    )
    first = service.submit(_request())
    assert first.action is not None
    approved = service.approve(first.action.id, remember=True)
    assert approved.status == "approved"
    permissions = service.permissions()
    assert len(permissions) == 1
    assert permissions[0].decision == "allow"
    assert permissions[0].tier == "low"
    second = service.submit(_request())
    assert second.decision.outcome == "allow"
    assert second.action is None

    denied_first = service.submit(
        _request("send_digest", key="send_digest:weekly")
    )
    assert denied_first.action is not None
    denied = service.deny(denied_first.action.id, remember=True)
    assert denied.status == "denied"
    denied_second = service.submit(
        _request("send_digest", key="send_digest:weekly")
    )
    assert denied_second.decision.outcome == "deny"
    assert denied_second.action is None
    assert len(service.permissions()) == 2
    assert service.revoke_permission("draft_message:digest") is True
    assert service.revoke_permission("draft_message:digest") is False
    assert service.submit(_request()).action is not None


def test_high_tier_never_remembers_and_claim_requires_approval(
    tmp_path: Path,
) -> None:
    path = tmp_path / "companion.sqlite3"
    clock = FakeClock()
    service = CompanionService(
        _config(),
        store=ApprovalStore(path),
        now=clock,
    )
    high = service.submit(_request("deploy", key="deploy:prod"))
    assert high.action is not None
    with pytest.raises(CompanionError, match="low and medium"):
        service.approve(high.action.id, remember=True)
    with pytest.raises(CompanionError, match="low and medium"):
        service.deny(high.action.id, remember=True)
    assert service.permissions() == ()
    approved = service.approve(high.action.id)
    assert approved.status == "approved"
    claimed = service.claim(high.action.id)
    assert claimed.status == "executed"
    assert claimed.executed_at == "2026-12-17T08:00:00+00:00"
    with pytest.raises(CompanionError, match="executed"):
        service.claim(high.action.id)


def test_claim_revalidates_enabled_and_allowlist(
    tmp_path: Path,
) -> None:
    path = tmp_path / "companion.sqlite3"
    clock = FakeClock()
    service = CompanionService(
        _config(),
        store=ApprovalStore(path),
        now=clock,
    )
    approved = service.submit(_request()).action
    assert approved is not None
    service.approve(approved.id)
    action = service.submit(
        _request("send_digest", key="send_digest:weekly")
    ).action
    assert action is not None

    disabled = CompanionService(
        _config(enabled=False),
        store=ApprovalStore(path),
        now=clock,
    )
    with pytest.raises(CompanionError, match="disabled"):
        disabled.claim(approved.id)
    with pytest.raises(CompanionError, match="disabled"):
        disabled.approve(action.id)
    denied = disabled.deny(action.id)
    assert denied.status == "denied"

    unlisted = CompanionService(
        _config(allowlist=(("notify", "trivial"),)),
        store=ApprovalStore(path),
        now=clock,
    )
    other = service.submit(
        _request("send_digest", key="send_digest:weekly")
    ).action
    assert other is not None
    service.approve(other.id)
    with pytest.raises(CompanionError, match="allowlisted"):
        unlisted.claim(other.id)


def test_expiry_is_lazy_and_reads_do_not_mutate_or_create(
    tmp_path: Path,
) -> None:
    missing = tmp_path / "missing" / "companion.sqlite3"
    store = ApprovalStore(missing)
    status = CompanionService(
        _config(),
        store=store,
        now=FakeClock(),
    ).status()
    assert status.database_present is False
    assert status.pending == 0
    assert not missing.exists()

    path = tmp_path / "companion.sqlite3"
    clock = FakeClock()
    store = ApprovalStore(path)
    service = CompanionService(_config(), store=store, now=clock)
    action = service.submit(_request()).action
    assert action is not None
    service.approve(action.id)
    clock.advance(hours=24, minutes=1)
    assert service.pending() == ()
    counts = service.status()
    assert counts.pending == 0
    assert counts.approved == 0
    assert counts.expired == 1
    events = store.events(action.id)
    assert [event.event for event in events] == ["submitted", "approved"]
    with pytest.raises(CompanionError, match="expired"):
        service.claim(action.id)
    with pytest.raises(CompanionError, match="expired"):
        service.approve(action.id)
    assert store.expire_due(now=clock.value) == 1
    events_after = store.events(action.id)
    assert events_after[-1].event == "expired"
    assert store.expire_due(now=clock.value) == 0

    pending_first = service.submit(
        _request("send_digest", key="send_digest:weekly")
    ).action
    assert pending_first is not None
    clock.advance(hours=25)
    assert service.pending() == ()
    raw = sqlite3.connect(path)
    try:
        row_status = raw.execute(
            "SELECT status FROM approval_actions WHERE id = ?",
            (pending_first.id,),
        ).fetchone()[0]
    finally:
        raw.close()
    assert row_status == "pending"
    assert store.expire_due(now=clock.value) == 1
    assert store.events(pending_first.id)[-1].event == "expired"


def test_approval_ids_are_bounded_to_sqlite_integer_range(
    tmp_path: Path,
) -> None:
    path = tmp_path / "companion.sqlite3"
    clock = FakeClock()
    store = ApprovalStore(path)
    service = CompanionService(_config(), store=store, now=clock)
    action = service.submit(_request()).action
    assert action is not None

    assert store.get(MAX_ACTION_ID, now=clock.value) is None
    for invalid in (MAX_ACTION_ID + 1, 10**30):
        with pytest.raises(ValueError, match="positive"):
            store.get(invalid, now=clock.value)
        with pytest.raises(ValueError, match="positive"):
            service.approve(invalid)
        with pytest.raises(ValueError, match="positive"):
            service.deny(invalid)
    assert service.approve(action.id).status == "approved"


def test_redaction_bounds_and_audit(
    tmp_path: Path,
) -> None:
    path = tmp_path / "companion.sqlite3"
    store = ApprovalStore(path)
    service = CompanionService(_config(), store=store, now=FakeClock())
    secret = "Authorization: Bearer super-secret-token-123456"
    request = _request(
        summary=f"Send digest {secret}",
        payload={
            "token": "sk-abcdefghijklmnopqrstuvwx",
            "nested": [f"password={secret}"],
            "number": 7,
        },
    )
    action = service.submit(request).action
    assert action is not None
    assert "super-secret-token" not in action.summary
    assert "sk-abcdef" not in json.dumps(action.payload)
    assert action.payload["number"] == 7
    assert action.payload["token"] == "[REDACTED]"
    service.approve(action.id, remember=True)
    events = store.events(action.id)
    assert all(
        "super-secret-token" not in json.dumps(event.detail)
        and "sk-abcdef" not in json.dumps(event.detail)
        for event in events
    )
    assert [event.event for event in events] == [
        "submitted",
        "approved",
        "permission_remembered",
    ]

    oversized = _request(
        summary="Too large",
        payload={"blob": "x" * (MAX_PAYLOAD_BYTES + 1)},
    )
    with pytest.raises(CompanionError, match="exceeds"):
        service.submit(oversized)
    with pytest.raises(CompanionError, match="finite"):
        service.submit(
            _request(summary="NaN", payload={"value": float("nan")})
        )
    nested: dict[str, object] = {}
    current = nested
    for _ in range(20):
        child: dict[str, object] = {}
        current["child"] = child
        current = child
    with pytest.raises(CompanionError, match="deeply"):
        service.submit(_request(summary="Deep", payload=nested))
    with pytest.raises(ValueError, match="mapping"):
        ActionRequest(  # type: ignore[arg-type]
            action_type="draft_message",
            permission_key="draft_message:digest",
            summary="Bad payload",
            payload=["not", "mapping"],
        )


def test_denied_requests_skip_payload_sanitization(
    tmp_path: Path,
) -> None:
    path = tmp_path / "companion.sqlite3"
    oversized = _request(
        summary="Too large",
        payload={"blob": "x" * (MAX_PAYLOAD_BYTES + 1)},
    )
    disabled = CompanionService(
        _config(enabled=False),
        store=ApprovalStore(path),
        now=FakeClock(),
    )
    assert disabled.submit(oversized).decision.outcome == "deny"
    assert not path.exists()

    service = CompanionService(
        _config(),
        store=ApprovalStore(path),
        now=FakeClock(),
    )
    unlisted = service.submit(
        _request(
            "unknown",
            key="unknown:one",
            payload={"value": float("nan")},
        )
    )
    assert unlisted.decision.outcome == "deny"
    assert not path.exists()


def test_decide_rejects_mismatched_or_high_tier_memory(
    tmp_path: Path,
) -> None:
    clock = FakeClock()
    store = ApprovalStore(tmp_path / "companion.sqlite3")
    service = CompanionService(_config(), store=store, now=clock)
    action = service.submit(_request()).action
    assert action is not None
    mismatched = PermissionMemory(
        permission_key="draft_message:digest",
        action_type="draft_message",
        tier="medium",
        decision="allow",
        updated_at="2026-12-17T08:00:00+00:00",
    )
    with pytest.raises(CompanionError, match="does not match"):
        store.decide(
            action.id,
            decision="approved",
            remember=mismatched,
            now=clock.value,
        )
    high = service.submit(_request("deploy", key="deploy:prod")).action
    assert high is not None
    high_memory = PermissionMemory(
        permission_key="deploy:prod",
        action_type="deploy",
        tier="high",
        decision="allow",
        updated_at="2026-12-17T08:00:00+00:00",
    )
    with pytest.raises(CompanionError, match="low and medium"):
        store.decide(
            high.id,
            decision="approved",
            remember=high_memory,
            now=clock.value,
        )


def test_default_companion_path_rejects_repository(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    target = tmp_path / "companion.sqlite3"
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(target))
    assert default_companion_path() == target.resolve()
    repo_path = Path(__file__).resolve().parents[1] / "companion.sqlite3"
    with pytest.raises(CompanionError, match="repository"):
        default_companion_path(repo_path)
    with pytest.raises(CompanionError, match="repository"):
        ApprovalStore(repo_path)
    with pytest.raises(CompanionError, match="memory"):
        ApprovalStore(":memory:")


def test_format_renderers_are_safe_for_unknown_status() -> None:
    clock = FakeClock()
    service = _service(clock)
    status = service.status()
    rendered = render_status(status)
    assert "Companion: enabled" in rendered
    assert "Voice: disabled" in rendered
    assert render_pending(()) == "No pending companion approvals."
    assert (
        render_permissions(())
        == "No remembered companion permissions."
    )


def _write_cli_config(path: Path) -> None:
    path.write_text(
        "[companion]\n"
        "enabled = true\n"
        "voice = false\n"
        "[companion.allowlist]\n"
        "draft_message = 'low'\n"
        "send_digest = 'medium'\n",
        encoding="utf-8",
    )


def test_cli_status_pending_approve_deny_permissions_and_revoke(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_path = tmp_path / "cli-companion.sqlite3"
    config_path = tmp_path / "jarvis.toml"
    _write_cli_config(config_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(db_path))
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(config_path))
    clock = FakeClock()
    monkeypatch.setattr(companion_approvals, "_utc_now", clock)
    service = CompanionService(
        load_companion_config(config_path),
        now=clock,
    )
    first = service.submit(
        _request(summary="Draft secret Authorization: Bearer abcdefghijklmnop")
    ).action
    second = service.submit(
        _request("send_digest", key="send_digest:weekly")
    ).action
    assert first is not None and second is not None

    assert cli.main(["companion", "status", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["enabled"] is True
    assert payload["pending"] == 2
    assert payload["allowlisted"] == 2

    assert cli.main(["companion", "pending"]) == 0
    output = capsys.readouterr().out
    assert f"#{first.id}" in output
    assert "Bearer abcdefghijklmnop" not in output

    assert cli.main(["companion", "pending", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["count"] == 2

    assert cli.main(["companion", "approve", str(first.id), "--remember"]) == 0
    assert "approved" in capsys.readouterr().out
    assert cli.main(["companion", "permissions", "--json"]) == 0
    permissions = json.loads(capsys.readouterr().out)
    assert permissions["count"] == 1
    assert permissions["permissions"][0]["permission_key"] == (
        "draft_message:digest"
    )
    assert cli.main(["companion", "deny", str(second.id)]) == 0
    assert "denied" in capsys.readouterr().out
    assert cli.main(["companion", "revoke", "draft_message:digest"]) == 0
    assert "Revoked" in capsys.readouterr().out
    assert cli.main(["companion", "revoke", "draft_message:digest"]) == 0
    assert "not found" in capsys.readouterr().out

    assert cli.main(["companion", "approve", str(second.id)]) == 1
    error = capsys.readouterr().err
    assert "denied" in error
    assert cli.main(["companion", "approve", "999"]) == 1
    assert "not found" in capsys.readouterr().err


def test_cli_read_only_paths_do_not_create_database(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_path = tmp_path / "never-created.sqlite3"
    config_path = tmp_path / "jarvis.toml"
    _write_cli_config(config_path)
    monkeypatch.setenv("JARVIS_COMPANION_DB", str(db_path))
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(config_path))
    assert cli.main(["companion", "status"]) == 0
    assert "Companion: enabled" in capsys.readouterr().out
    assert cli.main(["companion", "pending"]) == 0
    assert "No pending" in capsys.readouterr().out
    assert cli.main(["companion", "permissions", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["count"] == 0
    assert cli.main(["companion", "revoke", "draft_message:digest"]) == 0
    assert "not found" in capsys.readouterr().out
    assert not db_path.exists()


def test_cli_speak_disabled_does_not_run_shell(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    config_path = tmp_path / "jarvis.toml"
    config_path.write_text(
        "[companion]\nenabled = false\nvoice = true\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("JARVIS_CONFIG_PATH", str(config_path))

    def forbidden(*args: object, **kwargs: object) -> object:
        raise AssertionError("speaker must not run when disabled")

    monkeypatch.setattr(
        "jarvis_ext.companion.voice.subprocess.run",
        forbidden,
    )
    assert cli.main(["companion", "speak", "Hello", "there"]) == 1
    assert "disabled" in capsys.readouterr().err


class FakeRunner:
    def __init__(
        self,
        returncode: int = 0,
        stderr: bytes = b"",
        error: BaseException | None = None,
    ) -> None:
        self.returncode = returncode
        self.stderr = stderr
        self.error = error
        self.calls: list[tuple[list[str], dict[str, object]]] = []

    def __call__(
        self,
        args: list[str],
        **kwargs: object,
    ) -> subprocess.CompletedProcess[bytes]:
        self.calls.append((args, kwargs))
        if self.error is not None:
            raise self.error
        return subprocess.CompletedProcess(
            args=args,
            returncode=self.returncode,
            stdout=b"",
            stderr=self.stderr,
        )


def test_local_voice_redacts_text_over_stdin_and_reports_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("JARVIS_COMPANION_TTS_VOICE", raising=False)
    monkeypatch.delenv("JARVIS_COMPANION_TTS_RATE", raising=False)
    disabled = LocalVoice(CompanionConfig())
    with pytest.raises(VoiceError, match="disabled"):
        disabled.speak("hello")
    disabled_runner = FakeRunner()
    with pytest.raises(VoiceError, match="disabled"):
        LocalVoice(CompanionConfig(), runner=disabled_runner).speak("hello")
    assert disabled_runner.calls == []

    runner = FakeRunner()
    config = CompanionConfig(
        enabled=True,
        voice=True,
        tts_voice="Microsoft Zira Desktop",
        tts_rate=-3,
    )
    voice = LocalVoice(config, runner=runner)
    token = "Authorization: Bearer abcdefghijklmnopqrstuvwxyz"
    voice.speak(f"Hello {token} " + ("x" * 10000))
    assert len(runner.calls) == 1
    args, kwargs = runner.calls[0]
    assert args[0] == "powershell.exe"
    assert "-NoProfile" in args
    assert "-NonInteractive" in args
    assert "abcdefghijklmnopqrstuvwxyz" not in " ".join(args)
    sent = kwargs["input"]
    assert isinstance(sent, bytes)
    decoded = sent.decode("utf-8")
    assert "abcdefghijklmnopqrstuvwxyz" not in decoded
    assert len(decoded) <= 2000
    env = kwargs["env"]
    assert isinstance(env, dict)
    assert env["JARVIS_COMPANION_TTS_VOICE"] == "Microsoft Zira Desktop"
    assert env["JARVIS_COMPANION_TTS_RATE"] == "-3"
    assert kwargs["timeout"] == 30.0

    monkeypatch.setenv(
        "JARVIS_COMPANION_TTS_VOICE", "Microsoft David Desktop"
    )
    monkeypatch.setenv("JARVIS_COMPANION_TTS_RATE", "4")
    override_runner = FakeRunner()
    LocalVoice(config, runner=override_runner).speak("Override")
    _, override_kwargs = override_runner.calls[0]
    override_env = override_kwargs["env"]
    assert isinstance(override_env, dict)
    assert override_env["JARVIS_COMPANION_TTS_VOICE"] == (
        "Microsoft David Desktop"
    )
    assert override_env["JARVIS_COMPANION_TTS_RATE"] == "4"

    monkeypatch.setenv("JARVIS_COMPANION_TTS_RATE", "11")
    with pytest.raises(VoiceError, match="between -10 and 10"):
        LocalVoice(config, runner=FakeRunner()).speak("Bad rate")
    monkeypatch.setenv("JARVIS_COMPANION_TTS_RATE", "fast")
    with pytest.raises(VoiceError, match="between -10 and 10"):
        LocalVoice(config, runner=FakeRunner()).speak("Bad rate")
    monkeypatch.delenv("JARVIS_COMPANION_TTS_RATE")

    with pytest.raises(VoiceError, match="empty"):
        voice.speak("   ")
    failed = LocalVoice(
        config,
        runner=FakeRunner(
            returncode=2,
            stderr=b"Authorization: Bearer secretvalue12345",
        ),
    )
    with pytest.raises(VoiceError) as exc_info:
        failed.speak("hello")
    assert "secretvalue12345" not in str(exc_info.value)
    timeout = LocalVoice(
        config,
        runner=FakeRunner(
            error=subprocess.TimeoutExpired(["powershell.exe"], 30)
        ),
    )
    with pytest.raises(VoiceError, match="timed out"):
        timeout.speak("hello")
    missing = LocalVoice(
        config,
        runner=FakeRunner(error=FileNotFoundError("missing")),
    )
    with pytest.raises(VoiceError, match="could not start"):
        missing.speak("hello")
