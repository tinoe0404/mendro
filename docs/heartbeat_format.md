# Heartbeat Line Format (Contract v1 — Draft)

This document defines the single-line `key=value` heartbeat emitted every `60 s` by `mendro.run` and read by `testbed/episodes.py`. **Neither package imports the other**; a contract test on each side validates the same format and example line.

## 1. Line Format
One space-separated `key=value` line per `60 s` tick, with all 9 fields in fixed order:

```
ts=<float> samples=<int> mode=<cold_start|model> incident=<none|open|confirmed> collect_failures=<int> retrain_ok=<int> retrain_insufficient=<int> retrain_starved=<int> last_trained=<float|none>
```

## 2. Fields

| Field | Type / Values | Meaning |
|---|---|---|
| `ts` | `float` (POSIX seconds) | Guest wall-clock timestamp when the heartbeat was emitted |
| `samples` | `int` (`>= 0`) | Total samples stored since `mendro.run` started |
| `mode` | `cold_start` \| `model` | Current detector mode |
| `incident` | `none` \| `open` \| `confirmed` | Current incident tracker state (`confirmed` corresponds to `READY_FOR_PLANNING`) |
| `collect_failures` | `int` (`>= 0`) | Collector failures since start |
| `retrain_ok` | `int` (`>= 0`) | Successful detector retrains since start |
| `retrain_insufficient` | `int` (`>= 0`) | Retrain checks skipped due to insufficient samples since start |
| `retrain_starved` | `int` (`>= 0`) | Retrain checks starved since start |
| `last_trained` | `float` (POSIX seconds) \| `none` | Timestamp of the last successful retrain, or `none` if never trained |

## 3. Example Line

```
ts=1733090400.0 samples=1250 mode=model incident=none collect_failures=0 retrain_ok=1 retrain_insufficient=0 retrain_starved=0 last_trained=1733090340.0
```

## 4. Episode Driver Coupling Rule
- `testbed/episodes.py` reads the **latest** heartbeat line from the agent log without importing `mendro`.
- **Pre-episode clean baseline gate**: requires `incident=none` and `mode=model` (in addition to `make reset` passing the baseline band check).
- **Early-stop rule**: if stopping an episode early at "`READY` plus `10` minutes", the driver reads the **`incident` field** and treats `incident=confirmed` as `READY`. `mendro.livecheck` remains the scoring authority afterwards.
