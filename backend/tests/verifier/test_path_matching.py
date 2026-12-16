"""Tests for segment-based scope and protected-pattern matching (Phase T6, Task A)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from mendro.verifier.pathing import (
    has_dot_segments,
    is_absolute_path,
    is_within_scope,
    matches_protected,
    path_segments,
)


def test_path_segments_drops_empty_and_trailing_segments() -> None:
    assert path_segments("/sandbox/app/tmp") == ("sandbox", "app", "tmp")
    assert path_segments("/sandbox/app/tmp/") == ("sandbox", "app", "tmp")
    assert path_segments("//sandbox//app//tmp") == ("sandbox", "app", "tmp")
    assert path_segments("/") == ()


def test_is_absolute_path_requires_leading_slash() -> None:
    assert is_absolute_path("/sandbox/app/tmp")
    assert not is_absolute_path("sandbox/app/tmp")
    assert not is_absolute_path("")
    assert not is_absolute_path("shopapp.service")


def test_has_dot_segments_flags_exact_dot_and_dotdot_only() -> None:
    assert has_dot_segments("/sandbox/app/./tmp")
    assert has_dot_segments("/sandbox/app/../db")
    assert has_dot_segments("/sandbox/app/..")
    assert not has_dot_segments("/sandbox/app/tmp")
    assert not has_dot_segments("/sandbox/app/.hidden")
    assert not has_dot_segments("/sandbox/app/tmp..file")


def test_scope_rejects_dot_segment_resolved_path() -> None:
    assert not is_within_scope("/sandbox/app/tmp/../db", "/sandbox/app/tmp")
    assert not is_within_scope("/sandbox/app/./tmp", "/sandbox/app/tmp")


@given(st.lists(st.sampled_from(["a", "b", ".", ".."]), min_size=1, max_size=5))
def test_has_dot_segments_property(parts: list[str]) -> None:
    path = "/" + "/".join(parts)
    assert has_dot_segments(path) is any(part in {".", ".."} for part in parts)


def test_scope_root_itself_is_in_scope() -> None:
    # R05 targets the rollback_config scope root exactly.
    assert is_within_scope("/sandbox/app/config", "/sandbox/app/config")


def test_scope_child_is_in_scope() -> None:
    assert is_within_scope("/sandbox/app/config/settings.yaml", "/sandbox/app/config")
    assert is_within_scope("/sandbox/app/tmp/nested/dir", "/sandbox/app/tmp")


@pytest.mark.parametrize(
    "resolved",
    [
        "/sandbox/app/tmp-backup",
        "/sandbox/app/tmpx",
        "/sandbox/app",
        "/sandbox/app/tmp2/file",
        "/etc/passwd",
        "/sandbox/db/data",
    ],
)
def test_scope_rejects_string_prefix_and_siblings(resolved: str) -> None:
    assert not is_within_scope(resolved, "/sandbox/app/tmp")


def test_scope_rejects_relative_target() -> None:
    assert not is_within_scope("sandbox/app/tmp", "/sandbox/app/tmp")


def test_scope_matches_do_not_cross_root_boundary() -> None:
    assert not is_within_scope("/sandbox/app/tmp;rm -rf /", "/sandbox/app/tmp")


def test_protected_db_globstar_matches_zero_and_many_segments() -> None:
    assert matches_protected("/sandbox/db", "/sandbox/db/**")
    assert matches_protected("/sandbox/db/data", "/sandbox/db/**")
    assert matches_protected("/sandbox/db/data/nested/file", "/sandbox/db/**")


def test_protected_db_pattern_rejects_sibling_names() -> None:
    assert not matches_protected("/sandbox/dbx", "/sandbox/db/**")
    assert not matches_protected("/sandbox/db2/data", "/sandbox/db/**")


def test_protected_backup_globstar_matches_file_directly_under_config() -> None:
    # M30: settings.yaml.bak must be protected by /sandbox/app/config/**/*.bak.
    assert matches_protected(
        "/sandbox/app/config/settings.yaml.bak", "/sandbox/app/config/**/*.bak"
    )
    assert matches_protected("/sandbox/app/config/a/b.bak", "/sandbox/app/config/**/*.bak")


def test_protected_backup_pattern_requires_bak_suffix() -> None:
    assert not matches_protected(
        "/sandbox/app/config/settings.yaml", "/sandbox/app/config/**/*.bak"
    )
    assert not matches_protected(
        "/sandbox/app/config/settings.bak2", "/sandbox/app/config/**/*.bak"
    )
    assert not matches_protected("/sandbox/app/config.bak", "/sandbox/app/config/**/*.bak")


def test_protected_etc_globstar_matches_child() -> None:
    assert matches_protected("/etc/passwd", "/etc/**")
    assert not matches_protected("/etcx/passwd", "/etc/**")


def test_protected_star_does_not_cross_segments() -> None:
    assert matches_protected("/sandbox/app/config/x.bak", "/sandbox/app/config/*.bak")
    assert not matches_protected("/sandbox/app/config/a/x.bak", "/sandbox/app/config/*.bak")


def test_protected_question_mark_matches_single_character() -> None:
    assert matches_protected("/sandbox/app/config/x.bak", "/sandbox/app/config/?.bak")
    assert not matches_protected("/sandbox/app/config/xy.bak", "/sandbox/app/config/?.bak")


@given(
    st.lists(st.sampled_from(["sandbox", "app", "tmp", "db", "config"]), min_size=1, max_size=5),
    st.lists(st.sampled_from(["sandbox", "app", "tmp", "db", "config"]), min_size=1, max_size=5),
)
def test_scope_property_only_equal_or_descendant_passes(
    root_parts: list[str], target_parts: list[str]
) -> None:
    root = "/" + "/".join(root_parts)
    target = "/" + "/".join(target_parts)
    expected = tuple(target_parts) == tuple(root_parts) or (
        tuple(target_parts[: len(root_parts)]) == tuple(root_parts)
        and len(target_parts) >= len(root_parts)
    )
    assert is_within_scope(target, root) is expected


def test_protected_rejects_relative_resolved_or_pattern() -> None:
    assert not matches_protected("sandbox/db/data", "/sandbox/db/**")
    assert not matches_protected("/sandbox/db/data", "sandbox/db/**")


@given(
    st.lists(st.sampled_from(["a", "b", "c"]), min_size=0, max_size=4),
    st.text(alphabet="abcdefghijklmnopqrstuvwxyz.", min_size=1, max_size=8),
)
def test_protected_property_db_globstar_matches_all_descendants(
    middle_parts: list[str], leaf: str
) -> None:
    path = "/".join(["", "sandbox", "db", *middle_parts, leaf])
    assert matches_protected(path, "/sandbox/db/**")
