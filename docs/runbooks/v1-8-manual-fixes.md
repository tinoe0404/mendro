# V1-8 Manual Fixes Verification Runbook (VM Only)

> **Important:**
> - Run **ONE fault at a time** and always run `make reset` between faults.
> - Create `/sandbox/quarantine` and `/sandbox/archive` once before testing. Note that `make reset` only cleans `/sandbox/app/tmp` and `/sandbox/app/logs`; it will **not** remove `/sandbox/quarantine` or `/sandbox/archive` (leave them in place afterwards).
> - If anything looks wrong, run `make fault-stop` and then `make reset`.

## 1. Snapshot and pull

In UTM on the Mac, take snapshot `before-v1-8`, then boot and SSH in:

```
ssh mendro@192.168.64.2
```

```
cd ~/mendro
```

```
git checkout phase-V1-testbed
```

```
git pull
```

## 2. Create quarantine and archive folders (once)

```
mkdir -p /sandbox/quarantine /sandbox/archive
```

```
make reset
```

---

## 3. Fault 1: `disk_temp_files` (`clear_temp`)

Start the fault and wait **3 minutes** with load running:

```
make fault-temp
```

Observe the symptom:

```
df -h /sandbox
```

Apply the manual fix (move files to `/sandbox/quarantine`, never `rm`):

```
mv /sandbox/app/tmp/*.csv /sandbox/quarantine/
```

Confirm the fault cleared:

```
df -h /sandbox
```

Undo the manual fix (move files back):

```
mv /sandbox/quarantine/*.csv /sandbox/app/tmp/
```

Stop the fault and reset:

```
make fault-stop
```

```
make reset
```

---

## 4. Fault 2: `disk_logs` (`rotate_logs`)

Start the fault and wait **3 minutes** with load running:

```
make fault-logs
```

Observe the symptom:

```
df -h /sandbox
```

```
ls -lh /sandbox/app/logs/
```

Apply the manual fix (gzip into `/sandbox/archive`, then truncate in place):

```
gzip -c /sandbox/app/logs/shopapp.log > /sandbox/archive/shopapp.log.gz
```

```
truncate -s 0 /sandbox/app/logs/shopapp.log
```

Confirm the fault cleared:

```
df -h /sandbox
```

```
ls -lh /sandbox/app/logs/
```

Undo the manual fix (gunzip back):

```
gunzip -c /sandbox/archive/shopapp.log.gz > /sandbox/app/logs/shopapp.log
```

Stop the fault and reset:

```
make fault-stop
```

```
make reset
```

---

## 5. Fault 3: `memory_leak` (`restart_application`)

Start the fault and wait **5 minutes** with load running:

```
make fault-memory
```

Observe the symptom:

```
ps -o rss,cmd -C python
```

Apply the manual fix (restart `shopapp.service`):

```
sudo systemctl restart shopapp.service
```

Confirm the fault cleared:

```
ps -o rss,cmd -C python
```

```
curl -s http://127.0.0.1:8000/health
```

Stop the fault and reset:

```
make fault-stop
```

```
make reset
```

---

## 6. Fault 4: `service_down` (`restart_service`)

Start the fault and wait **90 seconds**:

```
make fault-db
```

Observe the symptom:

```
curl -s http://127.0.0.1:8000/health
```

Apply the manual fix (start `postgresql.service`):

```
sudo systemctl start postgresql.service
```

Confirm the fault cleared (`db_ok` is `true`):

```
curl -s http://127.0.0.1:8000/health
```

Stop the fault and reset:

```
make fault-stop
```

```
make reset
```

---

## 7. Fault 5: `config_error` (`rollback_config`)

Start the fault and wait **60 seconds**:

```
make fault-config
```

Observe the symptom:

```
vmstat 5 6
```

Apply the manual fix (verify SHA-256 checksum, then copy `.bak` over `settings.yaml`):

```
(cd /sandbox/app/config && sha256sum -c settings.yaml.bak.sha256)
```

```
cp /sandbox/app/config/settings.yaml.bak /sandbox/app/config/settings.yaml
```

Confirm the fault cleared (`config_version` increased after reload, `vmstat` returns to baseline mix):

```
curl -s http://127.0.0.1:8000/health
```

```
vmstat 5 6
```

Stop the fault and reset:

```
make fault-stop
```

```
make reset
```

---

## 8. Run test suites in the VM, power off, and snapshot

```
make testbed-test
```

```
make check
```

```
sudo poweroff
```

In UTM on the Mac, take snapshot `testbed-ready`.

---

## 9. Results Table Template

> VM output, pasted by developer

| Fault | Symptom seen | Fix command | Cleared (yes/no) | Undo ok |
|---|---|---|---|---|
| `disk_temp_files` | | `mv /sandbox/app/tmp/*.csv /sandbox/quarantine/` | | |
| `disk_logs` | | `gzip -c ... > /sandbox/archive/shopapp.log.gz && truncate -s 0 ...` | | |
| `memory_leak` | | `sudo systemctl restart shopapp.service` | | |
| `service_down` | | `sudo systemctl start postgresql.service` | | |
| `config_error` | | `sha256sum -c ... && cp settings.yaml.bak settings.yaml` | | |
