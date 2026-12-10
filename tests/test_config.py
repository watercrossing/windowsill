"""Tests for windowsill.config — loading and defaulting ~/.windowsill/config.toml.

These tests never touch the real ~/.windowsill: every call to load_config()
below points at a path under pytest's tmp_path fixture.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from windowsill.config import DEFAULTS, Config, load_config, state_dir

# ---------------------------------------------------------------------------
# Defaults, no file present
# ---------------------------------------------------------------------------


def test_defaults_used_when_no_file_exists(tmp_path: Path) -> None:
    cfg = load_config(tmp_path / "does-not-exist" / "config.toml")

    assert cfg["queue"]["max_parallel"] == 1
    assert cfg["queue"]["default_model"] == "opus"
    assert cfg["queue"]["default_timeout"] == "4h"
    assert cfg["queue"]["max_sessions_per_month"] == 60

    assert cfg["window"]["length"] == "5h"
    assert cfg["window"]["peak_band"] == {
        "days": "mon-fri",
        "start": "13:00",
        "end": "19:00",
        "tz": "Europe/London",
    }

    assert cfg["anchor"] == {
        "enabled": True,
        "time": "07:00",
        "model": "haiku",
        "body": "Reply with the single word: ok",
    }

    assert cfg["safety"] == {
        "allowed_tools": ["Read", "Edit", "Write", "Grep", "Glob", "Bash", "Task", "TodoWrite", "WebFetch", "WebSearch", "NotebookEdit"],
        "default_isolate": "worktree",
        "allow_dirty": False,
    }

    # design/decisions/notifications-are-opt-in.md: neither channel ships a
    # destination. A default recipient is an address that bounces (or
    # worse, someone else's); a default ntfy topic is a public one.
    assert cfg["notify"]["default"] == "none"
    assert cfg["notify"]["ntfy"] == {"url": "https://ntfy.sh"}
    assert cfg["notify"]["email"] == {"sendmail": "/usr/sbin/sendmail"}
    assert "to" not in cfg["notify"]["email"]
    assert "topic" not in cfg["notify"]["ntfy"]


def test_defaults_are_not_shared_mutable_state(tmp_path: Path) -> None:
    """Mutating one loaded config must not affect another load or DEFAULTS."""
    cfg1 = load_config(tmp_path / "config.toml")
    cfg1["queue"]["max_parallel"] = 99
    cfg1["safety"]["allowed_tools"].append("Task")

    cfg2 = load_config(tmp_path / "config.toml")
    assert cfg2["queue"]["max_parallel"] == 1
    assert cfg2["safety"]["allowed_tools"] == [
        "Read",
        "Edit",
        "Write",
        "Grep",
        "Glob",
        "Bash",
        "Task",
        "TodoWrite",
        "WebFetch",
        "WebSearch",
        "NotebookEdit",
    ]

    assert DEFAULTS["queue"]["max_parallel"] == 1
    assert DEFAULTS["safety"]["allowed_tools"] == [
        "Read",
        "Edit",
        "Write",
        "Grep",
        "Glob",
        "Bash",
        "Task",
        "TodoWrite",
        "WebFetch",
        "WebSearch",
        "NotebookEdit",
    ]


def test_returns_config_instance(tmp_path: Path) -> None:
    cfg = load_config(tmp_path / "config.toml")
    assert isinstance(cfg, Config)
    # Small, obvious interface: it's just a mapping.
    assert isinstance(cfg, dict)


# ---------------------------------------------------------------------------
# Partial user overrides merge over defaults
# ---------------------------------------------------------------------------


def test_partial_top_level_override_merges_with_defaults(tmp_path: Path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        """
        [queue]
        max_parallel = 4
        """
    )

    cfg = load_config(config_file)

    assert cfg["queue"]["max_parallel"] == 4
    # untouched queue keys keep their defaults
    assert cfg["queue"]["default_model"] == "opus"
    assert cfg["queue"]["default_timeout"] == "4h"
    assert cfg["queue"]["max_sessions_per_month"] == 60

    # untouched sections are entirely default
    assert cfg["window"]["length"] == "5h"
    assert cfg["anchor"]["enabled"] is True


def test_partial_nested_override_preserves_sibling_defaults(tmp_path: Path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        """
        [notify.ntfy]
        topic = "my-windowsill-topic"
        """
    )

    cfg = load_config(config_file)

    assert cfg["notify"]["ntfy"]["topic"] == "my-windowsill-topic"
    # sibling default inside the same nested table survives
    assert cfg["notify"]["ntfy"]["url"] == "https://ntfy.sh"
    # unrelated notify keys survive
    assert cfg["notify"]["default"] == "none"
    assert cfg["notify"]["email"] == {"sendmail": "/usr/sbin/sendmail"}


def test_peak_band_override_merges_field_by_field(tmp_path: Path) -> None:
    """peak_band is config, not code: overriding one field of the inline
    table must not clobber the other fields' defaults."""
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        """
        [window]
        peak_band = { tz = "America/New_York" }
        """
    )

    cfg = load_config(config_file)

    assert cfg["window"]["peak_band"]["tz"] == "America/New_York"
    assert cfg["window"]["peak_band"]["days"] == "mon-fri"
    assert cfg["window"]["peak_band"]["start"] == "13:00"
    assert cfg["window"]["peak_band"]["end"] == "19:00"
    # window.length wasn't touched
    assert cfg["window"]["length"] == "5h"


def test_list_values_are_replaced_not_merged(tmp_path: Path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        """
        [safety]
        allowed_tools = ["Read"]
        """
    )

    cfg = load_config(config_file)

    assert cfg["safety"]["allowed_tools"] == ["Read"]
    assert cfg["safety"]["default_isolate"] == "worktree"
    assert cfg["safety"]["allow_dirty"] is False


# ---------------------------------------------------------------------------
# Full file: every nested table from config.DEFAULTS loads verbatim --
# notifications included, which are commented out below because they are
# opt-in (design/decisions/notifications-are-opt-in.md). This is what a
# user who has actually turned them on has.
# ---------------------------------------------------------------------------


FULL_CONFIG_TOML = """
[queue]
max_parallel            = 1
default_model           = "opus"
default_timeout         = "4h"
max_sessions_per_month  = 60

[window]
length    = "5h"
peak_band = { days = "mon-fri", start = "13:00", end = "19:00", tz = "Europe/London" }

[anchor]
enabled = true
time    = "07:00"
model   = "haiku"
body    = "Reply with the single word: ok"

[safety]
allowed_tools   = ["Read", "Edit", "Write", "Grep", "Glob", "Bash"]
default_isolate = "worktree"
allow_dirty     = false

[warm]
lead            = "30m"
min_pct_free    = 20
deadline_margin = "20m"

[notify]
default       = "email"
on_rate_limit = true

[notify.ntfy]
url   = "https://ntfy.sh"
topic = "windowsill-nightly"

[notify.email]
to       = "you@your-real-domain"
from     = "noreply@your-real-domain"
sendmail = "/usr/sbin/sendmail"
"""


def test_full_example_config_round_trips(tmp_path: Path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(FULL_CONFIG_TOML)

    cfg = load_config(config_file)

    assert cfg["queue"] == {
        "max_parallel": 1,
        "default_model": "opus",
        "default_timeout": "4h",
        "max_sessions_per_month": 60,
    }
    assert cfg["window"] == {
        "length": "5h",
        "peak_band": {
            "days": "mon-fri",
            "start": "13:00",
            "end": "19:00",
            "tz": "Europe/London",
        },
    }
    assert cfg["anchor"] == {
        "enabled": True,
        "time": "07:00",
        "model": "haiku",
        "body": "Reply with the single word: ok",
    }
    assert cfg["safety"] == {
        "allowed_tools": ["Read", "Edit", "Write", "Grep", "Glob", "Bash"],
        "default_isolate": "worktree",
        "allow_dirty": False,
    }
    assert cfg["warm"] == {"lead": "30m", "min_pct_free": 20, "weekly_min_pct_free": 0, "deadline_margin": "20m", "min_run": "0m", "tick": "15m"}
    assert cfg["notify"] == {
        "default": "email",
        "on_rate_limit": True,
        "ntfy": {"url": "https://ntfy.sh", "topic": "windowsill-nightly"},
        "email": {
            "to": "you@your-real-domain",
            "from": "noreply@your-real-domain",
            "sendmail": "/usr/sbin/sendmail",
        },
    }


# ---------------------------------------------------------------------------
# Path / home overrides — must never touch the real ~/.windowsill
# ---------------------------------------------------------------------------


def test_home_override_resolves_to_dot_windowsill_config_toml(tmp_path: Path) -> None:
    state_dir_path = tmp_path / ".windowsill"
    state_dir_path.mkdir()
    (state_dir_path / "config.toml").write_text(
        """
        [queue]
        max_parallel = 7
        """
    )

    cfg = load_config(home=tmp_path)

    assert cfg["queue"]["max_parallel"] == 7
    assert cfg.path == state_dir_path / "config.toml"


def test_home_override_with_missing_file_gives_defaults(tmp_path: Path) -> None:
    cfg = load_config(home=tmp_path)
    assert cfg["queue"]["max_parallel"] == 1
    assert cfg.path == tmp_path / ".windowsill" / "config.toml"


# ---------------------------------------------------------------------------
# state_dir — always ~/.windowsill; a legacy ~/.ccq is not consulted
# ---------------------------------------------------------------------------


def test_state_dir_is_dot_windowsill_on_a_fresh_home(tmp_path: Path) -> None:
    assert state_dir(tmp_path) == tmp_path / ".windowsill"


def test_state_dir_ignores_a_stray_legacy_dot_ccq(tmp_path: Path) -> None:
    # An install left over from before the rename must not be silently
    # picked up — no migration, no warning, just a fresh .windowsill.
    (tmp_path / ".ccq").mkdir()

    assert state_dir(tmp_path) == tmp_path / ".windowsill"


def test_explicit_config_path_wins_over_home(tmp_path: Path) -> None:
    home_dir = tmp_path / "home"
    (home_dir / ".windowsill").mkdir(parents=True)
    (home_dir / ".windowsill" / "config.toml").write_text("[queue]\nmax_parallel = 2\n")

    explicit_file = tmp_path / "explicit-config.toml"
    explicit_file.write_text("[queue]\nmax_parallel = 3\n")

    cfg = load_config(explicit_file, home=home_dir)

    assert cfg["queue"]["max_parallel"] == 3
    assert cfg.path == explicit_file


def test_malformed_toml_raises(tmp_path: Path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text("this is not [ valid toml")

    with pytest.raises(Exception):
        load_config(config_file)


# ---------------------------------------------------------------------------
# [prompt]: runner.resolve_system_prompt's appended system prompt and its journal
# ---------------------------------------------------------------------------


def test_prompt_defaults_are_on_with_an_empty_override(tmp_path: Path) -> None:
    """Default on, per the `safety.allowed_tools` precedent (a default-on
    injection), not design/decisions/notifications-are-opt-in.md's "opt-in,
    never guessed" -- that rule is about not mailing strangers, a
    blast-radius concern that does not apply to a system prompt. `text`
    ships empty, meaning "use the built-in"."""
    cfg = load_config(tmp_path / "config.toml")
    assert cfg["prompt"] == {"enabled": True, "journal": True, "text": ""}


def test_prompt_journal_can_be_turned_off_alone(tmp_path: Path) -> None:
    """The journal is the expensive half (an Edit/Write per update, resident in
    context for the rest of the run), so it must be switchable without giving
    up the ~250-token unattended-behaviour prompt."""
    path = tmp_path / "config.toml"
    path.write_text("[prompt]\njournal = false\n")

    cfg = load_config(path)
    assert cfg["prompt"]["journal"] is False
    assert cfg["prompt"]["enabled"] is True
    assert cfg["prompt"]["text"] == ""


def test_prompt_text_override_merges_over_the_defaults(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text('[prompt]\ntext = "Only this. See {journal}."\n')

    cfg = load_config(path)
    assert cfg["prompt"]["text"] == "Only this. See {journal}."
    assert cfg["prompt"]["enabled"] is True


def test_prompt_defaults_are_not_shared_mutable_state(tmp_path: Path) -> None:
    cfg1 = load_config(tmp_path / "config.toml")
    cfg1["prompt"]["enabled"] = False

    assert load_config(tmp_path / "config.toml")["prompt"]["enabled"] is True
    assert DEFAULTS["prompt"]["enabled"] is True
