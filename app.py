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
        result = subprocess.run(
            ["ping", "-c", "1", "-t", "1", ip],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=3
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
