# V1-7 Signature Check Runbook (VM Only)

> **Important:** The full `make signature-check` run takes about **45 to 60 minutes**.
> Leave the VM alone during the run and do not open other SSH sessions.
> If a fault aborts or the machine looks wrong, immediately run `make fault-stop` and then `make reset`.
> Record the table and CSV results in `PROGRESS.md` labelled as `VM output, pasted by developer`.

## 1. Snapshot before V1-7

In UTM on the Mac, ensure `mendro-vm` is powered off and take snapshot `before-v1-7`, then boot the VM and SSH in:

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

## 3. Restart shopapp and verify clean baseline

```
sudo systemctl restart shopapp.service
```

```
make reset
```

Confirm `in_band=True` before continuing.

## 4. Dry-run the signature check

```
PYTHONPATH=. .venv/bin/python -m testbed.signature --dry-run
```

## 5. Run the real signature check (45–60 minutes)

```
make signature-check
```

## 6. Inspect the CSV report and reset

```
cat evaluation/signature_check.csv
```

```
make reset
```

Paste the table output and `evaluation/signature_check.csv` into `PROGRESS.md` labelled as `VM output, pasted by developer`.

## 7. Power off and snapshot

```
sudo poweroff
```

In UTM on the Mac, take snapshot `v1-7-done`.
