import subprocess
import time
import json
import csv
import requests
import logging
import os
import sys
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    # python-dotenv is optional; if it's not installed, env vars must be
    # set some other way (shell export, systemd unit, Docker env, etc.)
    pass

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('thingsboard_forwarder.log')
    ]
)

# Paths (Fetch_data is a sibling folder of ThingsBoard_forwarder at the project root)
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FETCH_DATA_DIR = os.path.join(PROJECT_ROOT, "Fetch_data")
CSV_FILE = os.path.join(FETCH_DATA_DIR, "modbus_data.csv")
FETCHING_SCRIPT = os.path.join(FETCH_DATA_DIR, "Fetching_data.py")
TOKEN_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "device_tokens.json")

# --- ThingsBoard configuration: set these via environment variables (.env) ---
THINGSBOARD_HOST = os.environ.get("THINGSBOARD_HOST", "http://localhost:8080")
TB_ADMIN_USERNAME = os.environ.get("TB_ADMIN_USERNAME")
TB_ADMIN_PASSWORD = os.environ.get("TB_ADMIN_PASSWORD")

DEVICE_TOKENS = {}
LAST_PROCESSED_LINE = 0


def load_device_tokens():
    global DEVICE_TOKENS
    try:
        if os.path.exists(TOKEN_FILE):
            with open(TOKEN_FILE, 'r') as f:
                DEVICE_TOKENS = json.load(f)
                logging.info(f"Loaded {len(DEVICE_TOKENS)} device tokens from file")
    except Exception as e:
        logging.error(f"Error loading device tokens: {str(e)}")


def save_device_tokens():
    try:
        with open(TOKEN_FILE, 'w') as f:
            json.dump(DEVICE_TOKENS, f)
            logging.info("Saved device tokens to file")
    except Exception as e:
        logging.error(f"Error saving device tokens: {str(e)}")


class CSVHandler(FileSystemEventHandler):
    def on_modified(self, event):
        if os.path.abspath(event.src_path) == os.path.abspath(CSV_FILE):
            process_new_data()


def get_or_create_device(device_ip):
    if device_ip in DEVICE_TOKENS:
        return DEVICE_TOKENS[device_ip]

    if not TB_ADMIN_USERNAME or not TB_ADMIN_PASSWORD:
        logging.error("TB_ADMIN_USERNAME / TB_ADMIN_PASSWORD are not set. "
                       "Set them as environment variables (see .env.example).")
        return None

    auth_url = f"{THINGSBOARD_HOST}/api/auth/login"
    auth_data = {"username": TB_ADMIN_USERNAME, "password": TB_ADMIN_PASSWORD}

    try:
        auth_response = requests.post(auth_url, json=auth_data)
        auth_response.raise_for_status()
        jwt_token = auth_response.json()['token']

        headers = {
            'Content-Type': 'application/json',
            'X-Authorization': f'Bearer {jwt_token}'
        }

        device_name = f"modbus_device_{device_ip.replace('.', '_')}"
        devices_url = f"{THINGSBOARD_HOST}/api/tenant/devices?deviceName={device_name}"
        devices_response = requests.get(devices_url, headers=headers)

        if devices_response.status_code == 200 and devices_response.json().get('data'):
            device_id = devices_response.json()['data'][0]['id']['id']
        else:
            device_data = {
                "name": device_name,
                "type": "modbus_device"
            }
            create_response = requests.post(
                f"{THINGSBOARD_HOST}/api/device",
                headers=headers,
                json=device_data
            )
            create_response.raise_for_status()
            device_id = create_response.json()['id']['id']

        creds_url = f"{THINGSBOARD_HOST}/api/device/{device_id}/credentials"
        creds_response = requests.get(creds_url, headers=headers)
        creds_response.raise_for_status()
        access_token = creds_response.json()['credentialsId']

        DEVICE_TOKENS[device_ip] = access_token
        save_device_tokens()
        return access_token

    except Exception as e:
        logging.error(f"Error getting/creating device: {str(e)}")
        return None


def process_new_data():
    global LAST_PROCESSED_LINE

    try:
        with open(CSV_FILE, 'r') as f:
            csv_reader = csv.DictReader(f)
            rows = list(csv_reader)

            for row in rows[LAST_PROCESSED_LINE:]:
                device_ip = row['device_ip']
                access_token = get_or_create_device(device_ip)

                if not access_token:
                    logging.error(f"Could not get access token for device {device_ip}")
                    continue

                telemetry = {
                    'ts': int(time.time() * 1000),
                    'values': {
                        'current': float(row['current']),
                        'voltage': float(row['voltage']),
                        'temperature': float(row['temperature']),
                        'power': float(row['power'])
                    }
                }

                tb_url = f"{THINGSBOARD_HOST}/api/v1/{access_token}/telemetry"
                response = requests.post(tb_url, json=telemetry)

                if response.status_code == 200:
                    logging.info(f"Successfully sent data to ThingsBoard for device {device_ip}")
                else:
                    logging.error(f"Failed to send data to ThingsBoard for device {device_ip}: {response.status_code}")

            LAST_PROCESSED_LINE = len(rows)

    except Exception as e:
        logging.error(f"Error processing CSV data: {str(e)}")


def main():
    load_device_tokens()

    try:
        fetching_process = subprocess.Popen([sys.executable, FETCHING_SCRIPT])
        logging.info("Started Fetching_data.py successfully")

        event_handler = CSVHandler()
        observer = Observer()
        # Watch the directory where the CSV is actually written
        observer.schedule(event_handler, path=FETCH_DATA_DIR, recursive=False)
        observer.start()
        logging.info(f"Started CSV file monitoring on {FETCH_DATA_DIR}")

        try:
            while True:
                time.sleep(5)
        except KeyboardInterrupt:
            observer.stop()
            fetching_process.terminate()
            logging.info("Stopping the application...")

        observer.join()
        fetching_process.wait()

    except Exception as e:
        logging.error(f"Error in main process: {str(e)}")


if __name__ == "__main__":
    main()
