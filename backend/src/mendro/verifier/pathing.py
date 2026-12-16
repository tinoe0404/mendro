"""Segment-based path scope and protected-pattern matching (Phase T6).

Scope and protected matching compare path segments, never raw string prefixes,
so ``/sandbox/app/tmp-backup`` is not inside ``/sandbox/app/tmp`` and
``/sandbox/dbx`` is not inside ``/sandbox/db``. A whole ``**`` segment matches
zero or more segments; ``*`` and ``?`` match within one segment only.
"""

from __future__ import annotations

from fnmatch import fnmatchcase


def is_absolute_path(value: str) -> bool:
    """Return True when the value is a POSIX absolute path."""
    return value.startswith("/")


def path_segments(value: str) -> tuple[str, ...]:
    """Split a path into non-empty segments, ignoring duplicate separators."""
    return tuple(segment for segment in value.split("/") if segment)


def has_dot_segments(value: str) -> bool:
    """Return True when the path contains a literal ``.`` or ``..`` segment."""
    return any(segment in {".", ".."} for segment in path_segments(value))


def is_within_scope(resolved: str, scope_root: str) -> bool:
    """Return True when ``resolved`` equals or sits below ``scope_root``.

    Comparison is by path segments, so a shared string prefix is not enough.
    Both arguments must be absolute and neither may contain ``.`` or ``..``
    segments; a relative or uncanonicalized target is never in scope.
    """
    if (
        not is_absolute_path(resolved)
        or not is_absolute_path(scope_root)
        or has_dot_segments(resolved)
        or has_dot_segments(scope_root)
    ):
        return False
    return path_segments(resolved)[: len(path_segments(scope_root))] == path_segments(scope_root)


def matches_protected(resolved: str, pattern: str) -> bool:
    """Return True when ``resolved`` matches a protected glob ``pattern``.

    A whole ``**`` segment matches zero or more segments (globstar). Inside a
    segment, ``*`` and ``?`` behave like ``fnmatch``. A non-absolute path never
    matches.
    """
    if not is_absolute_path(resolved) or not is_absolute_path(pattern):
        return False
    return _match_pattern(path_segments(pattern), path_segments(resolved))


def _match_pattern(pattern: tuple[str, ...], segments: tuple[str, ...]) -> bool:
    if not pattern:
        return not segments
    head, rest = pattern[0], pattern[1:]
    if head == "**":
        if _match_pattern(rest, segments):
            return True
        return bool(segments) and _match_pattern(pattern, segments[1:])
    if not segments:
        return False
    return fnmatchcase(segments[0], head) and _match_pattern(rest, segments[1:])
