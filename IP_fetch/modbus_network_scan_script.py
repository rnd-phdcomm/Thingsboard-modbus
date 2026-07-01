import json
import ipaddress
import socket
import threading
import os
import sys

# Add this directory to path so protocol_functions can always be imported,
# regardless of the working directory the script is launched from.
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# Load the configuration from the file that lives next to this script
CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.json')
with open(CONFIG_PATH, 'r') as f:
    config = json.load(f)


def import_protocol_function(protocol_name):
    """Dynamically import the function for the given protocol."""
    try:
        module = __import__("protocol_functions", fromlist=[protocol_name])
        return getattr(module, f"check_{protocol_name}_device")
    except (ImportError, AttributeError) as e:
        print(f"Error importing function for protocol {protocol_name}: {e}")
        return None


def scan_ip(ip, port, timeout, result_list, lock):
    """Scan a single IP for an open Modbus port and add to results if reachable."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            if s.connect_ex((str(ip), port)) == 0:
                print(f"Device found at {ip}")
                with lock:
                    result_list.append(str(ip))
    except Exception as e:
        print(f"Error scanning {ip}: {e}")


def scan_network(subnet, port, timeout):
    """Scan the network using threading for faster execution."""
    network = ipaddress.IPv4Network(subnet)
    threads = []
    results = []
    lock = threading.Lock()

    for ip in network.hosts():
        thread = threading.Thread(target=scan_ip, args=(ip, port, timeout, results, lock))
        threads.append(thread)
        thread.start()
        if len(threads) >= 50:  # Limit the number of concurrent threads
            for t in threads:
                t.join()
            threads = []

    for t in threads:
        t.join()

    return results


def main():
    selected_protocol = "modbus"
    protocol_function = import_protocol_function(selected_protocol)

    devices = scan_network(config["network_scan"]["subnet"],
                            config["modbus_settings"]["port"],
                            config["network_scan"]["scan_timeout"])

    if protocol_function:
        for device_ip in devices:
            print(f"\nChecking Modbus device at {device_ip}...")
            if protocol_function(device_ip, config["modbus_settings"]["port"],
                                  config["modbus_settings"]["timeout"],
                                  config["modbus_settings"]["retries"]):
                config["connected_devices"].append({"ip": device_ip, "protocol": "modbus"})

    output_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'connected_devices.json')
    with open(output_file, 'w') as f:
        json.dump(config["connected_devices"], f, indent=4)

    print("\nConnected devices:")
    for device in config["connected_devices"]:
        print(f"IP: {device['ip']}, Protocol: {device['protocol']}")


if __name__ == "__main__":
    main()
