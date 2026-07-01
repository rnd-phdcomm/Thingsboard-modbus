# Modbus → ThingsBoard Telemetry Pipeline

A three-stage pipeline that:

1. **Scans** a local network subnet for reachable Modbus TCP devices (`IP_fetch/`)
2. **Polls** those devices over Modbus and logs readings to CSV (`Fetch_data/`)
3. **Forwards** new CSV rows to a ThingsBoard server as telemetry (`ThingsBoard_forwarder/`)

```
project-root/
├── IP_fetch/
│   ├── modbus_network_scan_script.py   # Scans subnet, writes connected_devices.json
│   ├── protocol_functions.py           # Per-protocol reachability checks
│   └── config.json                     # Subnet + Modbus scan settings
├── Fetch_data/
│   └── Fetching_data.py                # Polls devices, writes modbus_data.csv
├── ThingsBoard_forwarder/
│   └── Data_to_thingsboard.py          # Watches CSV, pushes telemetry to ThingsBoard
├── requirements.txt
├── .env.example
└── .gitignore
```

The three stages talk to each other via **relative sibling folders**, so keep this
folder layout intact when you clone/deploy.

---

## ✅ Checklist — things you MUST change before running

| # | File | What to change | Why |
|---|------|-----------------|-----|
| 1 | `IP_fetch/config.json` | `network_scan.subnet` — set to **your** local subnet (e.g. `"192.168.0.0/24"`) | The default is a placeholder; scanning the wrong subnet finds nothing (or scans a network that isn't yours). |
| 2 | `IP_fetch/config.json` | `modbus_settings.port` | Only change if your devices don't use the standard Modbus TCP port `502`. |
| 3 | `IP_fetch/config.json` | `modbus_settings.timeout` / `retries` | Increase `timeout` if devices are slow to respond or on a Wi-Fi/routed network; increase `retries` on flaky links. |
| 4 | `Fetch_data/Fetching_data.py` | `PARAMETERS` dict (register numbers for `current`, `voltage`, `temperature`, `power`) | These register addresses are specific to one device model. **Check your device's Modbus register map / datasheet** and update the register numbers accordingly. |
| 5 | `Fetch_data/Fetching_data.py` | `START_ADDRESS`, `TOTAL_REGISTERS`, `ADDRESS_OFFSET` | Must match your device's input register block. Reading the wrong range will error or return garbage. |
| 6 | `Fetch_data/Fetching_data.py` | `POLLING_INTERVAL` | How often (seconds) to poll each device. Lower = more granular data, more device/network load. |
| 7 | `.env` (create from `.env.example`) | `THINGSBOARD_HOST` | URL of your ThingsBoard server, e.g. `http://192.168.1.50:8080` or your cloud instance. |
| 8 | `.env` | `TB_ADMIN_USERNAME` / `TB_ADMIN_PASSWORD` | Your real ThingsBoard tenant-admin login. **Do not** commit this file — it's already in `.gitignore`. |

> Nothing in this project auto-detects your network or device model — steps 1–6
> above are required, not optional, or the pipeline will find no devices / read
> the wrong data.

---

## Prerequisites

- Python 3.9+
- Access to the same local network/subnet as your Modbus devices
- A running ThingsBoard instance (self-hosted or cloud) with tenant-admin credentials
- Devices that speak **Modbus TCP** and expose the input registers you plan to read

## Setup

```bash
# 1. Clone the repo
git clone <your-repo-url>
cd modbus-thingsboard-pipeline

# 2. Create a virtual environment (recommended)
python3 -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Set up your environment file
cp .env.example .env
# then edit .env with your real ThingsBoard host + credentials

# 5. Edit IP_fetch/config.json with your subnet
# 6. Edit Fetch_data/Fetching_data.py with your device's register map
```

## Running

Run the forwarder — it will automatically launch the network scan + polling
process as a subprocess, then watch the resulting CSV and push new rows to
ThingsBoard:

```bash
cd ThingsBoard_forwarder
python Data_to_thingsboard.py
```

Or run the network scan and polling stage on its own (useful for testing
without ThingsBoard):

```bash
cd Fetch_data
python Fetching_data.py
```

Stop either process with `Ctrl+C`.

## What each stage produces

- `IP_fetch/connected_devices.json` — list of `{ "ip": ..., "protocol": "modbus" }` found on the last scan (regenerated each run, not committed to git)
- `Fetch_data/modbus_data.csv` — timestamped readings per device (append-only, not committed to git)
- `ThingsBoard_forwarder/device_tokens.json` — cached ThingsBoard device access tokens (not committed to git — treat as a secret)
- `ThingsBoard_forwarder/thingsboard_forwarder.log` — run log

## Notes / known limitations

- The network scanner does a raw TCP connect check on port 502 — it treats
  "port open" as "Modbus device present," which can produce false positives
  if something else is listening on that port.
- `Fetching_data.py` re-runs a full network scan every time it starts, but
  does **not** re-scan while the polling loop is running. Restart it to pick
  up newly connected devices.
- Credentials for ThingsBoard are read from environment variables via
  `python-dotenv`; if you deploy with Docker/systemd instead, set the same
  variables (`THINGSBOARD_HOST`, `TB_ADMIN_USERNAME`, `TB_ADMIN_PASSWORD`)
  through your deployment environment instead of a `.env` file.

## License

Add a license of your choice (e.g. MIT) before publishing publicly.
