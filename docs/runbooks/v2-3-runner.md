# V2-3 Agent Runner Runbook (VM Only)

## 1. Snapshot before V2-3

In UTM on the Mac, ensure `mendro-vm` is powered off and take snapshot `before-v2-3`, then boot the VM and SSH in:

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

## 3. Create `/var/lib/mendro` (once)

```
sudo mkdir -p /var/lib/mendro
```

```
sudo chown mendro:mendro /var/lib/mendro
```

## 4. Install and reload `mendro-agent.service`

```
sudo cp testbed/systemd/mendro-agent.service /etc/systemd/system/mendro-agent.service
```

```
sudo systemctl daemon-reload
```

## 5. Start `mendro-agent.service` and check heartbeats

```
sudo systemctl start mendro-agent.service
```

```
sudo journalctl -u mendro-agent -n 20 --no-pager
```

Wait 3 minutes, then check DB row count and heartbeat `samples`:

```
sqlite3 /var/lib/mendro/mendro.db "SELECT COUNT(*) FROM samples;"
```

```
sudo journalctl -u mendro-agent -n 20 --no-pager
```

## 6. Stop cleanly and verify no leftover process

```
sudo systemctl stop mendro-agent.service
```

```
sudo journalctl -u mendro-agent -n 20 --no-pager
```

```
pgrep -af "mendro.run" || echo "no leftover process"
```

## 7. Restart once to prove restart safety, then stop

```
sudo systemctl start mendro-agent.service
```

```
sudo journalctl -u mendro-agent -n 10 --no-pager
```

```
sudo systemctl stop mendro-agent.service
```

Paste the `journalctl` and `sqlite3` outputs into `PROGRESS.md` labelled as `VM output, pasted by developer`.

## 8. Power off and snapshot

```
sudo poweroff
```

In UTM on the Mac, take snapshot `v2-3-done`.
