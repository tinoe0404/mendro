# VM Runbook: Phase V1-4b VM Validation

This runbook contains the exact, ordered, copy-pasteable commands for the developer to run inside the VM (`mendro-vm`). Run one command per block. Do not modify commands or enable any service at boot.

---

## 1. Pre-flight Snapshot in UTM

Before starting, shut down the VM cleanly from UTM or run `sudo poweroff`, then take a UTM snapshot named `before-v1-4b`.

---

## 2. Connect to the VM and Update Repository

Connect via SSH from your Mac terminal:

```bash
ssh mendro@192.168.64.2
```

Navigate to repository root:

```bash
cd ~/mendro
```

Fetch latest branches:

```bash
git fetch --all
```

Check out the testbed branch:

```bash
git checkout phase-V1-testbed
```

Pull the latest commits:

```bash
git pull
```

---

## 3. Prerequisite Sandbox Creation

*Note: Phase V1-5 will automate this via `make sandbox`, but for Phase V1-4b, create and loop-mount the 2 GB ext4 sandbox image manually.*

Create the 2 GB image file:

```bash
fallocate -l 2G /home/mendro/sandbox.img
```

Format the image with ext4:

```bash
mkfs.ext4 -q /home/mendro/sandbox.img
```

Create mount directory:

```bash
sudo mkdir -p /sandbox
```

Add loop mount entry to `/etc/fstab`:

```bash
echo '/home/mendro/sandbox.img /sandbox ext4 loop,defaults,nofail 0 0' | sudo tee -a /etc/fstab
```

Mount the filesystem:

```bash
sudo mount /sandbox
```

Set directory ownership to user `mendro`:

```bash
sudo chown mendro:mendro /sandbox
```

Create the application directory structure:

```bash
mkdir -p /sandbox/app/tmp /sandbox/app/logs /sandbox/app/config /sandbox/ballast
```

Verify that `/sandbox` is an ext4 loop mount:

```bash
findmnt /sandbox
```

Check available space:

```bash
df -h /sandbox
```

---

## 4. Testbed Python Virtual Environment

Ensure the virtual environment is present and updated with dependencies:

```bash
.venv/bin/pip install -r testbed/requirements.txt
```

Install Linux-specific VM dependencies (`psycopg` and `uvicorn`):

```bash
.venv/bin/pip install -r testbed/requirements-vm.txt
```

Run testbed unit tests inside the VM to verify environment:

```bash
make testbed-test
```

---

## 5. PostgreSQL Database Setup

Create the PostgreSQL role `mendro` (peer auth via Unix socket):

```bash
sudo -u postgres createuser mendro
```

Create the application database `shopapp` owned by `mendro`:

```bash
sudo -u postgres createdb -O mendro shopapp
```

Apply the database schema:

```bash
psql -d shopapp -f testbed/shopapp/schema.sql
```

Verify database access:

```bash
psql -d shopapp -c "\dt"
```

---

## 6. Initial Configuration Setup

Copy initial healthy configuration into the sandbox config directory:

```bash
cp docs/examples/settings.yaml /sandbox/app/config/settings.yaml
```

Verify the configuration file:

```bash
cat /sandbox/app/config/settings.yaml
```

---

## 7. Review and Install Systemd Units

*Important: Install only `shopapp.service` and `shopload.service`. Do NOT install or start `mendro-agent.service`.*

Review `shopapp.service`:

```bash
cat testbed/systemd/shopapp.service
```

Copy `shopapp.service` to systemd directory:

```bash
sudo cp testbed/systemd/shopapp.service /etc/systemd/system/shopapp.service
```

Review `shopload.service`:

```bash
cat testbed/systemd/shopload.service
```

Copy `shopload.service` to systemd directory:

```bash
sudo cp testbed/systemd/shopload.service /etc/systemd/system/shopload.service
```

Reload systemd daemon:

```bash
sudo systemctl daemon-reload
```

*Note: Neither service has an `[Install]` section and neither service is enabled at boot.*

---

## 8. Review and Install Sudoers Configuration

Review sudoers file text:

```bash
cat testbed/sudoers/mendro-testbed
```

Validate the file syntax before installing:

```bash
sudo visudo -cf testbed/sudoers/mendro-testbed
```

Install sudoers configuration with strict permissions (`0440`, owned by `root:root`):

```bash
sudo install -m 0440 -o root -g root testbed/sudoers/mendro-testbed /etc/sudoers.d/mendro-testbed
```

Verify syntax of the installed file:

```bash
sudo visudo -cf /etc/sudoers.d/mendro-testbed
```

Note that user `mendro` may also have general password-authenticated `sudo` access on the VM, so testing with `sudo -n` (non-interactive, passwordless) is the real check that the `NOPASSWD` rules work and are scoped properly.

Verify an allowed rule works without a password (should output `inactive` or `active`):

```bash
sudo -n /usr/bin/systemctl is-active shopapp.service
```

Verify an unpermitted service is refused without a password (must fail with a password prompt error):

```bash
sudo -n /usr/bin/systemctl is-active ssh
```

---

## 9. Start and Validate Shop Application

Start `shopapp.service`:

```bash
sudo systemctl start shopapp.service
```

Check status:

```bash
sudo systemctl status shopapp.service
```

Verify HTTP health endpoint response:

```bash
curl -s http://127.0.0.1:8000/health
```

---

## 10. Run Short Load Generator Test (5 Minutes)

Start the load generator service:

```bash
sudo systemctl start shopload.service
```

Observe system CPU usage over 5 minutes (60 samples at 5-second intervals). Note that `top -b -n 1` is not used because its first pass reports a since-boot average rather than current CPU load:

```bash
vmstat 5 60
```

Record the observed `vmstat` CPU output as real VM output for the agent.

---

## 11. Clean Stop and Post-Test Verification

Stop the services:

```bash
sudo systemctl stop shopload.service
```

```bash
sudo systemctl stop shopapp.service
```

Confirm that neither service is running:

```bash
sudo systemctl is-active shopapp.service
```

```bash
sudo systemctl is-active shopload.service
```

Verify that no orphaned worker threads or processes remain:

```bash
pgrep -f "testbed.shopapp" || echo "Clean"
```

```bash
pgrep -f "testbed.load" || echo "Clean"
```

---

## 12. Final Snapshot

Shut down the VM cleanly:

```bash
sudo poweroff
```

In UTM, take a snapshot named `v1-4b-done`.

---

## 13. If Something Breaks

1. If any step fails, do not force changes or install unapproved packages.
2. Shut down the VM cleanly:
   ```bash
   sudo poweroff
   ```
3. In UTM, restore the `before-v1-4b` (or `repo-ready`) snapshot.
4. Start the VM again and report the exact error message and step to the Mac agent.
