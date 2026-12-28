"""Read-only Linux EvidenceSource for live VM planning (V3 H1).

This module provides a minimal, read-only evidence source. It does not execute
any fix action and does not run mutating commands.
"""

from __future__ import annotations

import hashlib
import math
import os
import re
import shutil
import stat
import subprocess
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, Protocol

import yaml

from mendro.config.settings import VerifierSettings
from mendro.evidence.base import EvidenceError, EvidenceTimeout
from mendro.models.core import Sample
from mendro.models.interfaces import EvidenceSource


class CommandRunner(Protocol):
    """Runs a read-only command and returns a completed process."""

    def __call__(self, argv: list[str], *, timeout_s: float) -> subprocess.CompletedProcess[str]:
        """Run *argv* with timeout."""
        ...


ProcessSnapshot = Callable[[int], Mapping[str, Any] | None]
CgroupPidsReader = Callable[[str], Sequence[int]]
MetricsProvider = Callable[[], Sample]
TcpPortConnections = Callable[[int], int]
FreeBytesProvider = Callable[[Path], int]
WritableChecker = Callable[[Path], bool]

_UNIT_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_.@-]*\.service$")


def _count_proc_net_tcp(
    port: int,
    proc_paths: Sequence[Path] = (Path("/proc/net/tcp"), Path("/proc/net/tcp6")),
) -> int:
    """Count established TCP connections on *port* from /proc/net/tcp{,6}."""
    target_hex = f"{port:04X}"
    count = 0
    readable = 0
    for proc_path in proc_paths:
        try:
            lines = proc_path.read_text(encoding="utf-8").splitlines()[1:]
        except OSError:
            continue
        readable += 1
        for line in lines:
            parts = line.split()
            if len(parts) < 4:
                continue
            local_addr, state = parts[1], parts[3]
            if state == "01" and local_addr.rsplit(":", 1)[-1].upper() == target_hex:
                count += 1
    if readable == 0:
        raise OSError("No /proc/net/tcp file readable")
    return count


def _default_tcp_port_connections(port: int) -> int:
    return _count_proc_net_tcp(port)


def _default_free_bytes(path: Path) -> int:
    return int(shutil.disk_usage(path).free)


def _default_writable_checker(path: Path) -> bool:
    return os.access(path, os.W_OK | os.X_OK)


def _default_command_runner(
    argv: list[str], *, timeout_s: float
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        argv,
        capture_output=True,
        text=True,
        timeout=timeout_s,
        check=False,
    )


def _default_cgroup_pids_reader(control_group: str) -> list[int]:
    cg_raw = control_group.strip()
    if not cg_raw:
        return []
    if not cg_raw.startswith("/") or ".." in cg_raw.split("/"):
        raise EvidenceError(f"Invalid control group: {control_group!r}")
    cg = cg_raw.strip("/")
    candidates = [
        Path("/sys/fs/cgroup") / cg / "cgroup.procs",
        Path("/sys/fs/cgroup") / cg / "tasks",
    ]
    for path in candidates:
        if path.exists():
            try:
                text = path.read_text(encoding="utf-8")
            except OSError:
                continue
            pids: list[int] = []
            for line in text.splitlines():
                line = line.strip()
                if line.isdigit():
                    pids.append(int(line))
            return pids
    return []


def _default_process_snapshot(pid: int) -> Mapping[str, Any] | None:
    # Read-only /proc fallback. Best-effort; V3 VM is Linux.
    status = Path(f"/proc/{pid}/status")
    if not status.exists():
        return None
    try:
        content = status.read_text(encoding="utf-8")
    except OSError:
        return None
    rss_kb = 0
    for line in content.splitlines():
        if line.startswith("VmRSS:"):
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                rss_kb = int(parts[1])
            break
    return {"pid": pid, "rss_bytes": rss_kb * 1024}


def _sha256_file(path: Path, *, max_bytes: int) -> str:
    digest = hashlib.sha256()
    total = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            total += len(chunk)
            if total > max_bytes:
                raise EvidenceError(f"File too large for checksum: {path}")
            digest.update(chunk)
    return digest.hexdigest()


def _parse_sha256_file(text: str) -> str | None:
    line = text.strip()
    if not line:
        return None
    token = line.split()[0].strip()
    if re.fullmatch(r"[a-fA-F0-9]{64}", token):
        return token.lower()
    return None


class LinuxEvidenceSource(EvidenceSource):
    """Minimal read-only EvidenceSource backed by injectable OS probes."""

    def __init__(
        self,
        *,
        metrics_provider: MetricsProvider,
        command_runner: CommandRunner = _default_command_runner,
        process_snapshot: ProcessSnapshot = _default_process_snapshot,
        cgroup_pids_reader: CgroupPidsReader = _default_cgroup_pids_reader,
        total_ram_bytes: int,
        scope_roots: Sequence[str] | None = None,
        timeout_s: float = 2.0,
        max_output_bytes: int = 65536,
        max_backup_checksum_bytes: int = 65536,
        max_dir_entries: int = 50000,
        max_dir_depth: int = 32,
        dir_walk_deadline_s: float = 2.0,
        monotonic: Callable[[], float] = time.monotonic,
        quarantine_dir: Path | str = Path("/var/lib/mendro/quarantine"),
        archive_dir: Path | str = Path("/var/lib/mendro/archive"),
        space_margin_bytes: int | None = None,
        busy_connection_threshold: int | None = None,
        tcp_port_connections: TcpPortConnections = _default_tcp_port_connections,
        free_bytes_provider: FreeBytesProvider = _default_free_bytes,
        writable_checker: WritableChecker = _default_writable_checker,
    ) -> None:
        self._metrics_provider = metrics_provider
        self._command_runner = command_runner
        self._process_snapshot = process_snapshot
        self._cgroup_pids_reader = cgroup_pids_reader
        self._total_ram_bytes = total_ram_bytes
        self._scope_roots = [Path(r).resolve(strict=False) for r in (scope_roots or [])]
        self._timeout_s = timeout_s
        self._max_output_bytes = max_output_bytes
        self._max_backup_checksum_bytes = max_backup_checksum_bytes
        self._max_dir_entries = max_dir_entries
        self._max_dir_depth = max_dir_depth
        self._dir_walk_deadline_s = dir_walk_deadline_s
        self._monotonic = monotonic
        self._quarantine_dir = Path(quarantine_dir)
        self._archive_dir = Path(archive_dir)
        self._space_margin_bytes = (
            VerifierSettings().space_margin_bytes
            if space_margin_bytes is None
            else space_margin_bytes
        )
        self._busy_connection_threshold = busy_connection_threshold
        self._tcp_port_connections = tcp_port_connections
        self._free_bytes_provider = free_bytes_provider
        self._writable_checker = writable_checker

    def _validate_unit_name(self, name: str) -> None:
        if not isinstance(name, str) or not _UNIT_NAME_RE.fullmatch(name):
            raise EvidenceError(f"Invalid unit name: {name!r}")

    def _run(self, argv: list[str]) -> subprocess.CompletedProcess[str]:
        try:
            runner = self._command_runner
            completed = runner(argv, timeout_s=self._timeout_s)
        except subprocess.TimeoutExpired as exc:
            raise EvidenceTimeout(f"Command timed out: {argv[0]}") from exc
        except EvidenceTimeout:
            raise
        except OSError as exc:
            raise EvidenceError(f"Command failed to start: {argv[0]}: {exc}") from exc
        out = completed.stdout or ""
        err = completed.stderr or ""
        if len(out.encode("utf-8", errors="ignore")) > self._max_output_bytes:
            raise EvidenceError(f"Command output too large: {argv[0]}")
        if len(err.encode("utf-8", errors="ignore")) > self._max_output_bytes:
            raise EvidenceError(f"Command stderr too large: {argv[0]}")
        return completed

    def _ensure_in_scope(self, target: Path) -> Path:
        resolved = target.resolve(strict=False)
        if not self._scope_roots:
            return resolved
        for root in self._scope_roots:
            if resolved.is_relative_to(root):
                return resolved
        raise EvidenceError(f"Path outside scope roots: {resolved}")

    def metrics(self) -> Sample:
        try:
            return self._metrics_provider()
        except (EvidenceError, EvidenceTimeout):
            raise
        except Exception as exc:
            raise EvidenceError(f"Metrics read failed: {exc}") from exc

    @staticmethod
    def _parse_key_value_lines(text: str) -> dict[str, str]:
        values: dict[str, str] = {}
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
        return values

    def service_state(self, name: str) -> dict[str, Any]:
        self._validate_unit_name(name)
        show = self._run(
            [
                "systemctl",
                "show",
                "--property=ActiveState,SubState,MainPID,LoadState",
                "--",
                name,
            ]
        )
        if show.returncode != 0:
            stderr = (show.stderr or "").strip()
            raise EvidenceError(f"systemctl show failed for {name}: {stderr or show.returncode}")
        values = self._parse_key_value_lines(show.stdout or "")
        main_pid_raw = values.get("MainPID", "")
        try:
            main_pid = int(main_pid_raw) if main_pid_raw else 0
        except ValueError:
            main_pid = 0
        active_state = values.get("ActiveState", "") or "unknown"
        state: dict[str, Any] = {
            "name": name,
            "active_state": active_state,
            "sub_state": values.get("SubState", ""),
            "main_pid": main_pid,
            "load_state": values.get("LoadState", ""),
        }
        if name == "shopapp.service":
            try:
                conns = self._tcp_port_connections(8000)
                state["connections"] = conns
                if self._busy_connection_threshold is not None:
                    state["busy"] = conns >= self._busy_connection_threshold
            except (OSError, EvidenceError):
                pass
        elif name == "postgresql.service" and active_state in {"inactive", "failed"}:
            state["busy"] = False
        return state

    def resolve_path(self, path: str) -> str:
        try:
            resolved = Path(path).resolve(strict=True)
        except FileNotFoundError as exc:
            raise EvidenceError(f"Cannot resolve path: {path}") from exc
        except OSError as exc:
            raise EvidenceError(f"Cannot resolve path: {path}: {exc}") from exc
        return str(resolved)

    def path_info(self, path: str) -> dict[str, Any]:
        raw = Path(path)
        scoped = self._ensure_in_scope(raw)
        try:
            st = raw.lstat()
        except FileNotFoundError as exc:
            raise EvidenceError(f"Path not found: {path}") from exc
        except OSError as exc:
            raise EvidenceError(f"Cannot stat path: {path}: {exc}") from exc
        try:
            is_symlink = stat.S_ISLNK(st.st_mode)
            is_dir = stat.S_ISDIR(st.st_mode)
            is_file = stat.S_ISREG(st.st_mode)
            if is_dir and not is_symlink:
                size_bytes = self._directory_size_bytes(scoped)
            else:
                size_bytes = int(st.st_size)
        except EvidenceError:
            raise
        except OSError as exc:
            raise EvidenceError(f"Cannot read path info: {path}: {exc}") from exc
        required_bytes = int(size_bytes) + self._space_margin_bytes
        info: dict[str, Any] = {
            "path": str(scoped),
            "exists": True,
            "is_dir": is_dir,
            "is_file": is_file,
            "is_symlink": is_symlink,
            "size_bytes": int(size_bytes),
            "mode": stat.S_IMODE(st.st_mode),
            "uid": int(st.st_uid),
            "gid": int(st.st_gid),
        }
        quarantine_ready = self._dest_ready(self._quarantine_dir, required_bytes)
        if quarantine_ready is not None:
            info["quarantine_writable"] = quarantine_ready
        archive_ready = self._dest_ready(self._archive_dir, required_bytes)
        if archive_ready is not None:
            info["archive_space_free"] = archive_ready
        return info

    def _dest_ready(self, dest_dir: Path, required_bytes: int) -> bool | None:
        try:
            probe = dest_dir
            while not probe.exists():
                if probe.parent == probe:
                    return False
                probe = probe.parent
            if not self._writable_checker(probe):
                return False
            return self._free_bytes_provider(probe) >= required_bytes
        except OSError:
            return None

    def _directory_size_bytes(self, root: Path) -> int:
        if not self._scope_roots:
            raise EvidenceError("Directory walk requires configured scope_roots")
        deadline = self._monotonic() + self._dir_walk_deadline_s
        total = 0
        entries_seen = 0
        # stack holds (path, depth)
        stack: list[tuple[Path, int]] = [(root, 0)]
        while stack:
            if self._monotonic() > deadline:
                raise EvidenceTimeout(f"Directory walk exceeded deadline: {root}")
            current, depth = stack.pop()
            try:
                with os.scandir(current) as entries:
                    for entry in entries:
                        if self._monotonic() > deadline:
                            raise EvidenceTimeout(f"Directory walk exceeded deadline: {root}")
                        entries_seen += 1
                        if entries_seen > self._max_dir_entries:
                            raise EvidenceError(f"Directory walk exceeded max entries: {root}")
                        try:
                            if entry.is_symlink():
                                # Do not follow symlinks; do not count target content.
                                continue
                            if entry.is_dir(follow_symlinks=False):
                                next_depth = depth + 1
                                if next_depth > self._max_dir_depth:
                                    raise EvidenceError(
                                        f"Directory walk exceeded max depth: {root}"
                                    )
                                stack.append((Path(entry.path), next_depth))
                            elif entry.is_file(follow_symlinks=False):
                                total += entry.stat(follow_symlinks=False).st_size
                        except EvidenceError:
                            raise
                        except OSError as exc:
                            raise EvidenceError(
                                f"Cannot read directory entry: {entry.path}: {exc}"
                            ) from exc
            except EvidenceError:
                raise
            except OSError as exc:
                raise EvidenceError(f"Cannot read directory: {current}: {exc}") from exc
        return total

    def backup_info(self, path: str) -> dict[str, Any]:
        target = self._ensure_in_scope(Path(path))
        if target.is_dir():
            target = self._ensure_in_scope(target / "settings.yaml")
        backup = self._ensure_in_scope(target.with_name(target.name + ".bak"))
        exists = backup.exists() and backup.is_file()
        info: dict[str, Any] = {
            "path": str(target),
            "backup_path": str(backup),
            "exists": exists,
        }
        if not exists:
            return info
        sha_path = self._ensure_in_scope(backup.with_name(backup.name + ".sha256"))
        try:
            if not sha_path.exists() or not sha_path.is_file():
                return info
            sha_size = sha_path.stat().st_size
            if sha_size > self._max_backup_checksum_bytes:
                return info
            expected = _parse_sha256_file(sha_path.read_text(encoding="utf-8"))
            if expected is None:
                return info
            actual = _sha256_file(backup, max_bytes=self._max_backup_checksum_bytes)
        except (OSError, UnicodeDecodeError, EvidenceError):
            # Cannot determine read-only checksum match: omit key (verifier -> UNKNOWN).
            return info
        info["checksum_matches"] = actual == expected
        return info

    def config_info(self, path: str) -> dict[str, Any]:
        target = self._ensure_in_scope(Path(path))
        if target.is_dir():
            target = self._ensure_in_scope(target / "settings.yaml")
        try:
            st = target.stat()
            if not stat.S_ISREG(st.st_mode):
                raise EvidenceError(f"Config path is not a regular file: {target}")
            if st.st_size > self._max_backup_checksum_bytes:
                raise EvidenceError(f"Config file too large: {target}")
            text = target.read_text(encoding="utf-8")
        except EvidenceError:
            raise
        except (OSError, UnicodeDecodeError) as exc:
            raise EvidenceError(f"Cannot read config file: {target}: {exc}") from exc

        try:
            raw = yaml.safe_load(text)
        except yaml.YAMLError as exc:
            return {"path": str(target), "valid": False, "errors": [f"YAML parse error: {exc}"]}

        if not isinstance(raw, dict):
            return {
                "path": str(target),
                "valid": False,
                "errors": [f"Config must be a YAML mapping, got {type(raw).__name__}"],
            }

        errors: list[str] = []
        for key in ("reload_interval_s", "report_interval_s"):
            if key in raw:
                val = raw[key]
                if (
                    isinstance(val, bool)
                    or not isinstance(val, (int, float))
                    or not math.isfinite(float(val))
                    or float(val) <= 0.0
                ):
                    errors.append(f"{key} must be > 0")
        if "background_workers" in raw:
            workers = raw["background_workers"]
            if isinstance(workers, bool) or not isinstance(workers, int) or workers < 1:
                errors.append("background_workers must be >= 1")

        return {"path": str(target), "valid": len(errors) == 0, "errors": errors}

    def process_info(self, name: str) -> dict[str, Any]:
        self._validate_unit_name(name)
        show = self._run(
            [
                "systemctl",
                "show",
                "-p",
                "MainPID",
                "-p",
                "ControlGroup",
                "--",
                name,
            ]
        )
        if show.returncode != 0:
            stderr = (show.stderr or "").strip()
            raise EvidenceError(f"systemctl show failed for {name}: {stderr or show.returncode}")
        values = self._parse_key_value_lines(show.stdout or "")
        main_pid_raw = values.get("MainPID", "")
        try:
            main_pid = int(main_pid_raw) if main_pid_raw else 0
        except ValueError:
            main_pid = 0
        control_group = values.get("ControlGroup", "").strip()

        pids: list[int] = []
        if control_group:
            try:
                pids.extend(int(p) for p in self._cgroup_pids_reader(control_group))
            except (EvidenceError, EvidenceTimeout):
                raise
            except Exception as exc:
                raise EvidenceError(f"Cannot read cgroup pids for {name}: {exc}") from exc
        if main_pid > 0:
            pids.append(main_pid)
        # dedupe, preserve order
        seen: set[int] = set()
        uniq: list[int] = []
        for pid in pids:
            if pid > 0 and pid not in seen:
                seen.add(pid)
                uniq.append(pid)

        snapshots: list[Mapping[str, Any]] = []
        for pid in uniq:
            snap = self._process_snapshot(pid)
            if snap is not None:
                snapshots.append(snap)
        if not snapshots:
            raise EvidenceError(f"Process not found for unit: {name}")

        rss_bytes = 0
        cpu_pct_total = 0.0
        cpu_pct_known = True
        for proc in snapshots:
            rss = proc.get("rss_bytes", 0)
            if isinstance(rss, bool) or not isinstance(rss, (int, float)):
                raise EvidenceError(f"Invalid rss_bytes for process {name}")
            rss_bytes += int(rss)
            if "cpu_pct" not in proc or proc["cpu_pct"] is None:
                cpu_pct_known = False
            else:
                cpu = proc["cpu_pct"]
                if isinstance(cpu, bool) or not isinstance(cpu, (int, float)):
                    raise EvidenceError(f"Invalid cpu_pct for process {name}")
                cpu_pct_total += float(cpu)
        if self._total_ram_bytes <= 0:
            raise EvidenceError("total_ram_bytes must be > 0")
        ram_pct = (rss_bytes / self._total_ram_bytes) * 100.0
        info: dict[str, Any] = {
            "name": name,
            "running": True,
            "process_count": len(snapshots),
            "rss_bytes": int(rss_bytes),
            "ram_pct": float(ram_pct),
            "main_pid": main_pid,
            "control_group": control_group,
        }
        if cpu_pct_known:
            info["cpu_pct"] = float(cpu_pct_total)
        return info
