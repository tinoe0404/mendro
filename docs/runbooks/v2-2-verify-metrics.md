# V2-2 Linux Metric Verification Runbook (VM Only)

## 1. Snapshot before V2-2

In UTM on the Mac, ensure `mendro-vm` is powered off and take snapshot `before-v2-2`, then boot the VM and SSH in:

```
ssh mendro@192.168.64.2
```

## 2. Pull latest code

```
cd ~/mendro
```

```
git checkout phase-V2-live
```

```
git pull
```

## 3. Install `sysstat` (provides `mpstat`)

```
sudo apt-get install -y sysstat
```

## 4. Run metric verification

```
make verify-metrics
```

Paste the full `VM output, pasted by developer` table, own-process exclusion result, `excluded_pids`, and `children_errors` into `PROGRESS.md`.

## 5. Power off and snapshot

```
sudo poweroff
```

In UTM on the Mac, take snapshot `v2-2-done`.
