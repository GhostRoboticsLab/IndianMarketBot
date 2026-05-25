# Raspberry Pi Setup

Tested on a Pi 4B (4 GB RAM, Raspberry Pi OS 64-bit Bookworm). A Pi 5 will be
faster; a Pi 3 will struggle when 100+ tickers are downloaded in one tick.

---

## Hardware

| Component | Minimum | Recommended |
|---|---|---|
| Pi model | 4B 2 GB | 4B 4 GB / 5 |
| Storage | 16 GB SD | 32 GB SD or SSD |
| Network | Wi-Fi | Ethernet (more reliable for yfinance) |
| Display (optional) | any HDMI | 1080p for the Textual TUI |

---

## OS prep

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3.11 python3.11-venv git build-essential libssl-dev
sudo timedatectl set-timezone Asia/Kolkata   # NSE-friendly logs
```

> If `python3.11` isn't in your apt repo, build from source or use pyenv.
> Python 3.11 is the minimum (`pyproject.toml`); 3.12 / 3.14 work too.

---

## Install

```bash
# Choose a directory the daemon user owns. We'll use /home/pi/imbot here.
cd ~
git clone https://github.com/GhostRoboticsLab/IndianMarketBot.git imbot
cd imbot

python3.11 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -e .                # add ".[dev]" if you want pytest

# Sanity check
imbot --help
pytest -q -m "not integration"  # 69 unit tests
```

State directory (writable by the service user):

```bash
sudo mkdir -p /var/lib/imbot
sudo chown pi:pi /var/lib/imbot
```

---

## systemd

```bash
sudo cp scripts/imbot.service /etc/systemd/system/imbot.service
sudo systemctl daemon-reload
sudo systemctl enable --now imbot

# Watch it run
journalctl -u imbot -f
```

The provided unit file:
- Runs as `pi:pi` (edit if you use a different user)
- Sets `IMBOT_HOME=/var/lib/imbot`
- `Restart=on-failure` brings the daemon back if it crashes
- `MemoryMax=1G` `CPUQuota=80%` — generous limits, plenty for the Pi 4

---

## Always-on Dashboard

Two options for the always-on screen:

### Option A — Direct console (no desktop env)

If the Pi has no GUI installed, the easiest path is `getty` autologin + TUI
on boot.

```bash
# Autologin pi on tty1
sudo raspi-config
# → System Options → Boot/Auto Login → Console Autologin

# Append to /home/pi/.bashrc
echo '
if [ "$(tty)" = "/dev/tty1" ]; then
  cd ~/imbot && source venv/bin/activate && exec imbot ui
fi' >> ~/.bashrc
```

Reboot — the Pi boots straight into the Textual dashboard. `Ctrl+C` drops
to a shell.

### Option B — Desktop kiosk

If you've got the full desktop image:

```bash
# Autostart imbot ui in a terminal at login
mkdir -p ~/.config/autostart
cat > ~/.config/autostart/imbot-ui.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=IndianMarketBot UI
Exec=lxterminal --command "bash -c 'cd ~/imbot && source venv/bin/activate && imbot ui; exec bash'"
X-GNOME-Autostart-enabled=true
EOF
```

---

## Network & DNS

yfinance hits `query1.finance.yahoo.com` and friends — make sure DNS works.
For long-running stability:

```bash
# 1. Time sync (Pi clocks drift)
sudo apt install -y systemd-timesyncd
sudo systemctl enable --now systemd-timesyncd
timedatectl                            # should say "synced: yes"

# 2. Watchdog for the network (optional but recommended)
sudo apt install -y resolvconf
```

If your Pi sits behind a captive portal at home, schedule a re-auth or use
ethernet.

---

## Common gotchas

1. **Wheels for `duckdb` / `numpy` on aarch64**: with Python 3.11 on
   Raspberry Pi OS Bookworm, prebuilt wheels exist on PyPI. If you see
   `Building wheel for duckdb`, you've got the wrong Python version or
   arch. Stick with the official Python 3.11 from apt.

2. **`pyxirr` build**: requires `cargo` if no wheel matches. Easiest
   workaround: `pip install pyxirr --no-build-isolation` after installing
   Rust via `curl https://sh.rustup.rs -sSf | sh`.

3. **NSE holidays drift each year**: extend the set in
   `src/indianmarket/data/market_calendar.py` once a year (see the comment
   in that file). Submit a PR upstream when you do.

4. **The Textual app on 80×24 SSH terminals**: resize. Layout collapses
   below ~100 cols but it's tight. SSH from a real terminal, not the Pi's
   default 80-wide tty.

---

## Quick smoke after install

```bash
imbot db init
imbot project --years 5                      # pure math, instant
imbot fire --budget 500 --no-log             # one-shot screener (hits Yahoo)
sudo systemctl start imbot                   # daemon
sleep 90
imbot db inspect                             # should show health beats + events
imbot ui                                     # Ctrl+C to quit
```

If all four succeed, you're good. Welcome to the Pi club.
