# V1-6b Fault Scripts Runbook (VM Only)

> **Important:** Run **ONE fault at a time** and never leave a fault active.
> If anything looks wrong, immediately run `make fault-stop` and then `make reset`.
> Record every observation in `PROGRESS.md` labelled as `VM output, pasted by developer`.

## 1. Snapshot before V1-6b

In UTM on the Mac, ensure `mendro-vm` is powered off and take snapshot `before-v1-6b`, then boot the VM and SSH in:

```
ssh mendro@192.168.64.2
```

## 2. Pull latest code

```
cd ~/mendro
```

```
git checkout phase-V1-testbed
```

```
git pull
```

## 3. Create the labels directory (once)

```
sudo mkdir -p /var/lib/mendro-testbed/labels
```

```
sudo chown mendro:mendro /var/lib/mendro-testbed/labels
```

## 4. Reset to a clean baseline

```
make reset
```

## 5. Test each fault one at a time

### Fault 1: `disk_temp_files`

```
make fault-temp
```

Wait 1–2 minutes with load running, then observe disk usage:

```
df -h /sandbox
```

Inspect the label JSON:

```
cat /var/lib/mendro-testbed/labels/*.json
```

Stop and reset:

```
make fault-stop
```

```
make reset
```

### Fault 2: `disk_logs`

```
make fault-logs
```

Wait 1–2 minutes with load running, then observe disk usage:

```
df -h /sandbox
```

Inspect the label JSON:

```
cat /var/lib/mendro-testbed/labels/*.json
```

Stop and reset:

```
make fault-stop
```

```
make reset
```

### Fault 3: `memory_leak`

```
make fault-memory
```

Wait 1–2 minutes with load running, then observe RAM usage:

```
free -m
```

Inspect the label JSON:

```
cat /var/lib/mendro-testbed/labels/*.json
```

Stop and reset:

```
make fault-stop
```

```
make reset
```

### Fault 4: `service_down`

```
make fault-db
```

Observe health endpoint and CPU:

```
curl -s http://127.0.0.1:8000/health
```

```
vmstat 5 6
```

Inspect the label JSON:

```
cat /var/lib/mendro-testbed/labels/*.json
```

Stop and reset:

```
make fault-stop
```

```
make reset
```

### Fault 5: `config_error`

```
make fault-config
```

Observe CPU:

```
vmstat 5 6
```

Inspect the label JSON:

```
cat /var/lib/mendro-testbed/labels/*.json
```

Stop and reset:

```
make fault-stop
```

```
make reset
```

## 6. Power off and snapshot

```
sudo poweroff
```

In UTM on the Mac, take snapshot `v1-6b-done`.
