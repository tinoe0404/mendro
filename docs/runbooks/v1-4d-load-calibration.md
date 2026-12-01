# V1-4d Load Calibration Runbook

## Purpose

Find the base-rps value that keeps the VM CPU in the 15–40 % busy band
(us + sy from vmstat) so the memory-leak signature is visible without
saturating the host. No rate is chosen until measured.

## Prerequisites

- VM built per the V1-4b runbook, snapshot taken.
- shopapp running and healthy.

## Steps

### 1. Snapshot the VM

```
sudo virsh snapshot-create-as mendro-testbed pre-calibration
```

### 2. SSH into the VM

```
ssh testbed@<vm-ip>
```

### 3. Pull latest code and activate the venv

```
cd /var/lib/mendro-testbed/mendro
```

```
git pull
```

```
source .venv/bin/activate
```

### 4. Start the shop app (if not already running)

```
sudo systemctl start shopapp
```

```
curl -s http://127.0.0.1:8000/health
```

Expect `{"status":"ok"}`.

### 5. Calibration sweep

Run three rates in order: 50, 100, 200 requests per second.
Between each run, let the app cool down for 60 seconds and re-check
health.

#### Rate 50

Terminal A — load:

```
python -m testbed.load --base-rps 50 --duration-s 120 --tick-s 1.0
```

Terminal B — CPU measurement (runs 24 samples at 5-second intervals):

```
vmstat 5 24
```

Paste both outputs into the results table below.

Check health between runs:

```
curl -s http://127.0.0.1:8000/health
```

Wait 60 seconds before the next rate.

#### Rate 100

Terminal A — load:

```
python -m testbed.load --base-rps 100 --duration-s 120 --tick-s 1.0
```

Terminal B — CPU measurement:

```
vmstat 5 24
```

Paste both outputs into the results table below.

Check health between runs:

```
curl -s http://127.0.0.1:8000/health
```

Wait 60 seconds before the next rate.

#### Rate 200

Terminal A — load:

```
python -m testbed.load --base-rps 200 --duration-s 120 --tick-s 1.0
```

Terminal B — CPU measurement:

```
vmstat 5 24
```

Paste both outputs into the results table below.

### 6. Check for clamping and errors

If the load summary shows a non-zero error rate or many clamped steps,
the rate is too high for the VM and the CPU measurement is unreliable.
Lower the rate or increase `--max-requests-per-step`.

### 7. Stop the shop app

```
sudo systemctl stop shopapp
```

Verify nothing is left listening:

```
pgrep -a uvicorn
```

Expect no output.

### 8. Snapshot after calibration

```
sudo virsh snapshot-create-as mendro-testbed post-calibration
```

## Results

> VM output, pasted by developer

| Rate (rps) | Duration (s) | Steps | Errors | Clamped | Avg us+sy % | Notes |
| ---------- | ------------ | ----- | ------ | ------- | ----------- | ----- |
| 50         | 120          |       |        |         |             |       |
| 100        | 120          |       |        |         |             |       |
| 200        | 120          |       |        |         |             |       |

## Decision

Target band: 15–40 % busy (us + sy). Pick the highest rate that stays
in band with zero errors and minimal clamping. Record the chosen rate
in PROGRESS.md. If no rate fits, adjust VM resources or tick interval
and re-run.
