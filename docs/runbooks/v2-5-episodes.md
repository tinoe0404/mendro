# Runbook: V2-5 Episodes & Livecheck (VM)

Run all commands in `/home/mendro/mendro` on `mendro-vm` after `git pull` on `phase-V2-live`.

## 1. Unit & Contract Tests
```bash
make v2-test
make testbed-test
```

## 2. Dry Run (No Faults Executed)
```bash
.venv/bin/python -m testbed.episodes --dry-run
```

## 3. Single-Episode Smoke Run
Run one `disk_temp_files` episode to verify clean-baseline gating, fault injection, reset, and `livecheck`:
```bash
.venv/bin/python -m testbed.episodes --only disk_temp_files:1 --manifest /var/lib/mendro-testbed/episodes/smoke_manifest.json
```
Score the smoke run:
```bash
SOAK_START=$(date -d '1 hour ago' +%s)
.venv/bin/python -m mendro.livecheck \
  --db /var/lib/mendro/mendro.db \
  --labels /var/lib/mendro-testbed/labels \
  --soak-start "$SOAK_START" \
  --out-csv evaluation/v2_run/smoke_livecheck.csv
```

## 4. Kill and Resume Verification
1. Start a single episode:
   ```bash
   .venv/bin/python -m testbed.episodes --only config_error:1 --manifest /var/lib/mendro-testbed/episodes/kill_manifest.json
   ```
2. Interrupt mid-episode with `Ctrl-C` (or `kill -TERM <pid>`).
3. Re-run the exact same command; confirm it stops any active fault, runs `make reset`, skips completed episodes, and finishes cleanly.

## 5. Soak Check Before Starting Full Episodes
After the `>= 18 h` soak finishes and **before** starting the 25-episode driver, run `livecheck` on the soak data to record the observed noise-open rate and false-READY count:
```bash
journalctl -u mendro-agent.service -o cat --no-pager | grep " ts=" > /tmp/mendro_soak_hb.log
wc -l /tmp/mendro_soak_hb.log
.venv/bin/python -m mendro.livecheck \
  --db /var/lib/mendro/mendro.db \
  --labels /var/lib/mendro-testbed/labels \
  --soak-start <SOAK_START_POSIX> \
  --heartbeat-log /tmp/mendro_soak_hb.log \
  --out-csv evaluation/v2_run/soak_livecheck.csv
```

## 6. Unattended Full Driver (25 Episodes)
Launch with `nohup` and disconnect SSH so SSH traffic does not pollute `net_kbps`:
```bash
nohup .venv/bin/python -m testbed.episodes > /var/lib/mendro-testbed/episodes/driver.log 2>&1 &
echo $! > /var/lib/mendro-testbed/episodes/driver.pid
```
To check progress later:
```bash
ps -p "$(cat /var/lib/mendro-testbed/episodes/driver.pid)" -o pid,etime,cmd
tail -n 20 /var/lib/mendro-testbed/episodes/driver.log
cat /var/lib/mendro-testbed/episodes/manifest.json
```

## 7. Preflight and Circuit Breaker Troubleshooting
- **Preflight failure** (`no fresh heartbeat from mendro-agent.service: is the agent running, and is this user in the systemd-journal group?`):
  Before starting any fault (including after a restart), the driver reads the journal heartbeat once and exits non-zero if no parseable heartbeat is found within `180 s`. Check `driver.log` to see whether `journalctl failed` (permission/unit error) or `no heartbeat lines yet`, then verify `systemctl is-active mendro-agent.service` and `id -nG` (ensure the user is in `systemd-journal`).
- **Circuit breaker in `manifest.json`**:
  If `3` consecutive episodes are marked `skipped_dirty`, the driver stops the run, sets `"stop_reason": "circuit_breaker: 3 consecutive skipped_dirty (...)"` in `/var/lib/mendro-testbed/episodes/manifest.json`, prints the message, and exits non-zero. Fix the underlying agent or journal issue, then re-run the exact same driver command to resume from the manifest.
