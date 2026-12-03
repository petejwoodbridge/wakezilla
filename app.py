#!/usr/bin/env python3
"""
WakeZilla
A simple Flask app to wake your PCs from your iMac.
"""

import socket
import struct
import subprocess
import threading
import webbrowser
from flask import Flask, render_template, request, jsonify, send_from_directory
import json
import os

app = Flask(__name__)

# ─── CONFIG FILE ────────────────────────────────────────────────────────────
CONFIG_FILE = os.path.join(os.path.dirname(__file__), "machines.json")

def load_machines():
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE) as f:
            return json.load(f)
    # Default example machines — edit these!
    return [
        {"id": "pc1", "name": "Gaming PC",    "mac": "AA:BB:CC:DD:EE:FF", "broadcast": "192.168.1.255"},
        {"id": "pc2", "name": "Work PC",      "mac": "11:22:33:44:55:66", "broadcast": "192.168.1.255"},
    ]

def save_machines(machines):
    with open(CONFIG_FILE, "w") as f:
        json.dump(machines, f, indent=2)

# ─── WAKE ON LAN ─────────────────────────────────────────────────────────────
def send_magic_packet(mac_address: str, broadcast: str = "255.255.255.255", port: int = 9):
    """Send a WoL magic packet to the given MAC address."""
    # Clean the MAC address
    mac_clean = mac_address.replace(":", "").replace("-", "").replace(".", "")
    if len(mac_clean) != 12:
        raise ValueError(f"Invalid MAC address: {mac_address}")

    # Build magic packet: 6x 0xFF + 16x MAC
    mac_bytes = bytes.fromhex(mac_clean)
    magic_packet = b"\xff" * 6 + mac_bytes * 16

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.sendto(magic_packet, (broadcast, port))

# ─── SHELLY SMART PLUG ───────────────────────────────────────────────────────
# Talks to the plug's local HTTP API. Gen1 plugs use /relay/0, Gen2+ (Plus,
# Pro, Gen3, Gen4) use the RPC API. The generation is detected once per IP.
_shelly_gen_cache = {}

def _shelly_get_json(ip: str, path: str):
    import urllib.request
    host = ip.strip().removeprefix("http://").removeprefix("https://").rstrip("/")
    with urllib.request.urlopen(f"http://{host}{path}", timeout=3) as r:
        return json.loads(r.read().decode())

def _shelly_gen(ip: str) -> int:
    if ip not in _shelly_gen_cache:
        info = _shelly_get_json(ip, "/shelly")
        _shelly_gen_cache[ip] = int(info.get("gen", 1))
    return _shelly_gen_cache[ip]

def shelly_get_state(ip: str) -> bool:
    if _shelly_gen(ip) >= 2:
        return bool(_shelly_get_json(ip, "/rpc/Switch.GetStatus?id=0")["output"])
    return bool(_shelly_get_json(ip, "/relay/0")["ison"])

def shelly_set_state(ip: str, on: bool) -> bool:
    if _shelly_gen(ip) >= 2:
        _shelly_get_json(ip, f"/rpc/Switch.Set?id=0&on={'true' if on else 'false'}")
        return shelly_get_state(ip)
    return bool(_shelly_get_json(ip, f"/relay/0?turn={'on' if on else 'off'}")["ison"])

def shelly_power_cycle(ip: str, off_seconds: int) -> None:
    """Turn off, and have the plug itself turn back on after off_seconds."""
    if _shelly_gen(ip) >= 2:
        _shelly_get_json(ip, f"/rpc/Switch.Set?id=0&on=false&toggle_after={off_seconds}")
    else:
        _shelly_get_json(ip, f"/relay/0?turn=off&timer={off_seconds}")

def _find_machine(machine_id):
    return next((m for m in load_machines() if m["id"] == machine_id), None)

# ─── ROUTES ──────────────────────────────────────────────────────────────────
@app.route("/assets/<path:filename>")
def assets(filename):
    return send_from_directory(os.path.join(os.path.dirname(__file__), "assets"), filename)

@app.route("/")
def index():
    machines = load_machines()
    resp = render_template("index.html", machines=machines)
    from flask import make_response
    response = make_response(resp)
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    return response

@app.route("/status/<machine_id>")
def status(machine_id):
    machines = load_machines()
    machine = next((m for m in machines if m["id"] == machine_id), None)
    if not machine:
        return jsonify({"status": "unknown", "error": "Machine not found"}), 404
    ip = machine.get("ip", "").strip()
    if not ip:
        return jsonify({"status": "unknown"})
    try:
        # Up to 3 pings over 3s, stopping at the first reply (-o), so a single
        # dropped or slow reply (Wi-Fi power saving, waking NIC) doesn't
        # flip the machine to OFFLINE.
        result = subprocess.run(
            ["ping", "-c", "3", "-o", "-t", "3", ip],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5
        )
        online = result.returncode == 0
    except (subprocess.TimeoutExpired, Exception):
        online = False
    return jsonify({"status": "online" if online else "offline"})

@app.route("/wake/<machine_id>", methods=["POST"])
def wake(machine_id):
    machines = load_machines()
    machine = next((m for m in machines if m["id"] == machine_id), None)
    if not machine:
        return jsonify({"success": False, "error": "Machine not found"}), 404
    try:
        send_magic_packet(machine["mac"], machine.get("broadcast", "255.255.255.255"))
        return jsonify({"success": True, "message": f"Magic packet sent to {machine['name']}"})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@app.route("/plug/<machine_id>", methods=["GET"])
def plug_status(machine_id):
    machine = _find_machine(machine_id)
    if not machine or not machine.get("shelly", "").strip():
        return jsonify({"success": False, "error": "No Shelly plug configured"}), 404
    try:
        return jsonify({"success": True, "on": shelly_get_state(machine["shelly"].strip())})
    except Exception as e:
        return jsonify({"success": False, "error": f"Plug unreachable: {e}"}), 502

@app.route("/plug/<machine_id>", methods=["POST"])
def plug_set(machine_id):
    machine = _find_machine(machine_id)
    if not machine or not machine.get("shelly", "").strip():
        return jsonify({"success": False, "error": "No Shelly plug configured"}), 404
    want_on = bool((request.get_json(silent=True) or {}).get("on"))
    try:
        on = shelly_set_state(machine["shelly"].strip(), want_on)
        return jsonify({"success": True, "on": on,
                        "message": f"{machine['name']} plug {'ON' if on else 'OFF'}"})
    except Exception as e:
        return jsonify({"success": False, "error": f"Plug unreachable: {e}"}), 502

POWER_CYCLE_OFF_SECONDS = 10

@app.route("/plug/<machine_id>/cycle", methods=["POST"])
def plug_cycle(machine_id):
    machine = _find_machine(machine_id)
    if not machine or not machine.get("shelly", "").strip():
        return jsonify({"success": False, "error": "No Shelly plug configured"}), 404
    try:
        shelly_power_cycle(machine["shelly"].strip(), POWER_CYCLE_OFF_SECONDS)
    except Exception as e:
        return jsonify({"success": False, "error": f"Plug unreachable: {e}"}), 502

    # Fallback in case the BIOS doesn't power on after AC loss: send a WoL
    # packet shortly after the plug comes back on.
    if machine.get("mac"):
        def _wake_later():
            import time
            time.sleep(POWER_CYCLE_OFF_SECONDS + 20)
            try:
                send_magic_packet(machine["mac"], machine.get("broadcast", "255.255.255.255"))
            except Exception:
                pass
        threading.Thread(target=_wake_later, daemon=True).start()

    return jsonify({"success": True, "off_seconds": POWER_CYCLE_OFF_SECONDS,
                    "message": f"{machine['name']} power cycling ({POWER_CYCLE_OFF_SECONDS}s off)"})

@app.route("/machines", methods=["GET"])
def get_machines():
    return jsonify(load_machines())

@app.route("/machines", methods=["POST"])
def update_machines():
    data = request.get_json()
    save_machines(data)
    return jsonify({"success": True})

@app.route("/shutdown", methods=["POST"])
def shutdown():
    import signal
    os.kill(os.getpid(), signal.SIGTERM)
    return jsonify({"success": True})

def _open_browser():
    """Wait until Flask is accepting connections, then open the browser."""
    import time
    import urllib.request
    url = "http://localhost:3000"
    for _ in range(40):  # try for up to 20 seconds
        try:
            urllib.request.urlopen(url, timeout=0.5)
            webbrowser.open(url)
            return
        except Exception:
            time.sleep(0.5)
    webbrowser.open(url)  # last-resort attempt

if __name__ == "__main__":
    print("=" * 50)
    print("  WakeZilla running!")
    print("  Open: http://localhost:3000")
    print("=" * 50)
    threading.Thread(target=_open_browser, daemon=True).start()
    app.run(host="127.0.0.1", port=3000, debug=False)
