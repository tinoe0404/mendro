# V1-5 Sandbox, Ballast, and Reset Runbook (VM Only)

## Prerequisites

- Phase V1-4f completed and `mendro-vm` powered off.
- Take a UTM snapshot named `before-v1-5` before starting.

## 1. Snapshot before V1-5

In UTM on the Mac, shut down the VM if running and take snapshot `before-v1-5`, then boot the VM and SSH in:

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

## 3. Print sandbox commands (optional)

`make sandbox` only prints the sandbox creation commands; it never executes them:

```
make sandbox
```

## 4. Verify the existing sandbox

The 2 GB sandbox already exists from V1-4b. **Do NOT run `fallocate`, `mkfs.ext4`, the `/etc/fstab` line, `mount`, or `chown` again**, because `mkfs.ext4` would reformat the existing sandbox image.

Verify the ext4 loop mount:

```
findmnt /sandbox
```

Ensure the required directories exist (harmless if already present):

```
mkdir -p /sandbox/app/tmp /sandbox/app/logs /sandbox/app/config /sandbox/ballast
```

## 5. Seed the known-good config

```
PYTHONPATH=. .venv/bin/python -m testbed.scripts.reset --seed
```

## 6. Create the ballast file (~50% disk usage)

```
make ballast
```

## 7. Start the shop app and verify health

```
sudo systemctl start postgresql.service
```

```
sudo systemctl start shopapp.service
```

```
curl -s http://127.0.0.1:8000/health
```

## 8. Run `make reset` twice

First reset:

```
make reset
```

Second reset (verifies idempotency):

```
make reset
```

## 9. Check disk usage and record band readings

```
df -h /sandbox
```

Paste the outputs of `findmnt /sandbox`, `df -h /sandbox`, and both `make reset` runs (including CPU, RAM, and disk band readings) into `PROGRESS.md` labelled as `VM output, pasted by developer`.

## 10. Power off and snapshot

```
sudo poweroff
```

In UTM on the Mac, take snapshot `v1-5-done`.
