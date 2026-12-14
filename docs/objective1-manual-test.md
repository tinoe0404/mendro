# Objective 1 Manual Test Checklist (Collect & Detect)

Short manual checklist for verifying Objective 1 (`mendro` collector, detector, runner, and `testbed` fault scripts) on `mendro-vm` starting from a clean snapshot (`testbed-ready`, `v2-5-vm-tests-done`, or `v2-run-done`).

> **Execution status (2026-12-14)**:
> - Section 3 (**Offline Check >= 30 min**): **DONE** in V2-8 on 2026-12-09 (`07:22:54`–`07:54:54 UTC`, `33` heartbeats, `samples 587->971`, `collect_failures=0`, `PASS` — `PROGRESS.md` VM output).
> - Sections 1, 2, and 4 (**Interactive manual fault-injection walkthrough**): **NOT YET RUN** (parked; automated 25-episode run completed in V2-7 instead).

---

## 1. Clean Start & Baseline Check
1. Boot `mendro-vm` in UTM and SSH in (`ssh mendro@192.168.64.2`), then `cd ~/mendro` and `source .venv/bin/activate`.
2. Reset the sandbox and start `postgresql`, `shopapp`, and `shopload`:
   - `make reset` -> exits `0` with `cpu_pct`, `ram_pct`, `disk_pct` all `[OK]`.
3. Start the agent service:
   - `sudo systemctl start mendro-agent.service`
   - `systemctl is-active postgresql shopapp shopload mendro-agent` -> all 4 print `active`.
4. Watch the heartbeat log:
   - `journalctl -u mendro-agent.service -f -o cat`
   - Confirm a `ts=... mode=cold_start|model incident=none collect_failures=0` line arrives every `60 s` (matching `docs/heartbeat_format.md`).

---

## 2. Fault Injection & Event Lines (Per Fault)
Ensure `mode=model` is active before testing detection. Run each fault one at a time, watch `journalctl -u mendro-agent.service -f -o cat` for `OPENED`, `READY_FOR_PLANNING`, and `CLEARED`, then reset:

1. **`disk_temp_files`**:
   - `make fault-temp`
   - Confirm `/var/lib/mendro-testbed/labels/disk_temp_files-*.json` is written and `/sandbox` usage rises (`df -h /sandbox`).
   - Observe detector log (`OPENED` / `READY_FOR_PLANNING`), then stop and reset: `make reset`.
   - Confirm `CLEARED` in `journalctl` and `/sandbox` back near `50%`.
2. **`disk_logs`**:
   - `make fault-logs` -> observe log growth and detector events -> `make reset` -> confirm `CLEARED`.
3. **`memory_leak`**:
   - `make fault-memory` -> observe RAM rise (`free -m`) and detector events (note: may only reach `OPENED` under `0017` signature) -> `make reset` -> confirm `CLEARED`.
4. **`service_down`**:
   - `make fault-db` -> confirm `systemctl is-active postgresql` is `inactive` -> observe detector events -> `make reset` -> confirm `postgresql` `active` and `CLEARED`.
5. **`config_error`**:
   - `make fault-config` -> confirm `/sandbox/app/config/settings.yaml` changed (note: expected `FINDING` under `0012` carve-out; `cpu_pct` alone rarely triggers `READY`) -> `make reset` -> confirm `settings.yaml` restored.

---

## 3. Offline Check (`>= 30 min`)
1. With `mendro-agent.service` active, record the latest `ts=` and `samples=` from `journalctl -u mendro-agent.service -n 3 --no-pager -o cat`.
2. Disable the VM network interface (`sudo ip link set enp0s1 down` in the UTM console, or disconnect the UTM network adapter).
3. Wait at least `30` minutes, then re-enable the network (`sudo ip link set enp0s1 up`).
4. Confirm `journalctl -u mendro-agent.service` emitted ~30+ consecutive `ts=` heartbeats with `samples=` increasing and `collect_failures=0`.

---

## 4. Clean Teardown
1. Stop all testbed/agent services if leaving idle:
   - `sudo systemctl stop mendro-agent.service shopload.service shopapp.service`
2. Confirm no leftover fault or episode driver is running (`pgrep -af testbed.episodes` returns nothing).
