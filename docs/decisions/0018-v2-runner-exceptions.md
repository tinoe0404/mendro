# Decision 0018: V2 Runner Exception Handling and `flock` Instance Lock

## Context
Phase V2-3 (`backend/src/mendro/run.py`) runs the collector and detector pipeline as an unattended systemd service (`mendro-agent.service`) and emits a `key=value` heartbeat line every `60 s`.

## Decisions

### 1. By-design catch-all in `emit_heartbeat`
- **Site**: `backend/src/mendro/run.py` (`emit_heartbeat`), `except Exception as exc:`.
- **Reason**: Building or formatting a heartbeat snapshot is observational only. An unexpected error in reading stats or formatting must never crash the collection and detection pipeline. It logs the full traceback via `logger.exception` and returns `False` so the runner continues to the next beat.

### 2. Advisory `fcntl.flock` single-instance lock
- **Change**: Replaced the `O_CREAT | O_EXCL` lock file with `fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)` on an open file descriptor held for the process lifetime.
- **Reason**: If the agent is killed (`SIGKILL`) or the VM crashes, the kernel automatically releases the `flock` on the closed file descriptor, allowing `systemd` or the developer to restart `mendro-agent.service` immediately without manual lock-file cleanup. `run.py` contains zero file-deletion calls.

### 3. Deviations from `docs/V2_LIVE_DESIGN.md` §2.3
- **`--heartbeat-s` flag**: Added `--heartbeat-s` (default `60`, validated `1..3600`) to `mendro.run` in addition to the five flags listed in §2.3 (`--db-path`, `--disk-path`, `--interval-s`, `--policy`, `--log-level`).
- **Single-instance `flock` lock**: Added `InstanceLock` (`<db-path>.lock`) to prevent concurrent runners on the same SQLite database.
