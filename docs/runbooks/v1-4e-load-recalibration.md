# V1-4e Concurrent Load Re-calibration Runbook

## Purpose

Re-calibrate load generator rates (50, 100, 150 requests per second) using concurrent workers (`--workers 4`) to achieve the target 15% to 40% CPU utilization band (`us + sy` from vmstat) on the VM. A steady 20% to 30% busy utilization is ideal. No rate is chosen until measured.

## Validity Criteria

A calibration measurement is valid only if:
- `errors` is near 0.
- `clamped_steps` is 0.
- `late_steps` is near 0.

The target band of about 15% to 40% busy is a design proposal; aim for a steady 20% to 30%.

## Prerequisites

- VM built per V1-4b runbook.
- Working copy clean.

## Steps

### 1. Snapshot the VM before re-calibration

```
sudo virsh snapshot-create-as mendro-testbed before-v1-4e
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

### 4. Start the shop app

```
sudo systemctl start shopapp
```

```
curl -s http://127.0.0.1:8000/health
```

Expect `{"status":"ok"}`.

### 5. Calibration sweep

Run three rates in order: 50, 100, 150 requests per second.
Between each run, verify health and wait 60 seconds for cooldown.

#### Rate 50

Terminal A — load generator:

```
python -m testbed.load --base-url http://127.0.0.1:8000 --seed 1 --base-rps 50 --max-requests-per-step 1000 --workers 4 --duration-s 120
```

Terminal B — CPU measurement (24 samples at 5-second intervals = 120 seconds):

```
vmstat 5 24
```

Paste outputs into the results table below.

Health check:

```
curl -s http://127.0.0.1:8000/health
```

Wait 60 seconds before the next rate.

#### Rate 100

Terminal A — load generator:

```
python -m testbed.load --base-url http://127.0.0.1:8000 --seed 1 --base-rps 100 --max-requests-per-step 1000 --workers 4 --duration-s 120
```

Terminal B — CPU measurement:

```
vmstat 5 24
```

Paste outputs into the results table below.

Health check:

```
curl -s http://127.0.0.1:8000/health
```

Wait 60 seconds before the next rate.

#### Rate 150

Terminal A — load generator:

```
python -m testbed.load --base-url http://127.0.0.1:8000 --seed 1 --base-rps 150 --max-requests-per-step 1000 --workers 4 --duration-s 120
```

Terminal B — CPU measurement:

```
vmstat 5 24
```

Paste outputs into the results table below.

Health check:

```
curl -s http://127.0.0.1:8000/health
```

### 6. Stop the shop app and verify clean state

```
sudo systemctl stop shopapp
```

Verify nothing is left listening:

```
pgrep -a uvicorn
```

Expect no output.

### 7. Snapshot after re-calibration

```
sudo virsh snapshot-create-as mendro-testbed v1-4e-done
```

## Results

> VM output, pasted by developer

| rate | achieved_rps | us | sy | id | errors | clamped_steps | late_steps |
| ---- | ------------ | -- | -- | -- | ------ | ------------- | ---------- |
| 50   |              |    |    |    |        |               |            |
| 100  |              |    |    |    |        |               |            |
| 150  |              |    |    |    |        |               |            |

## Decision

Target band: 15–40% busy (`us + sy`), aiming for a steady 20–30%. Pick the rate that achieves this band with minimal late steps and zero clamping/errors. Record the chosen rate in PROGRESS.md.
