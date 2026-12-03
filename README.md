# WakeZilla

<img src="assets/wakezillalogo.png" alt="WakeZilla logo" width="180">

**The giant monster of Wake-on-LAN.**

WakeZilla is a tiny web app that runs on any machine on your local network and lets you wake up your sleeping PCs with a single click. Like Godzilla stomping through Tokyo, except instead of chaos and destruction it just turns your computer on. Remotely. From your browser.

No subscriptions. No cloud. No nonsense. Just magic packets and beautiful neon pixels.

## Setup (one time)

### 1. Install Python dependencies
Open Terminal on your iMac and run:
```bash
pip3 install flask
```

### 2. Put the files somewhere permanent
Move the `wakezilla` folder somewhere you won't lose it, e.g.:
```
~/wakezilla/
```

### 3. Set your machine MAC addresses

Copy the example config to get started:
```bash
cp machines.example.json machines.json
```

Then edit `machines.json` (or use the in-app editor) and replace the placeholder values with your real ones.

> `machines.json` is excluded from Git — your MAC addresses and IPs stay on your machine.

**How to find a PC's MAC address:**
- Windows: `ipconfig /all` in Command Prompt → look for "Physical Address"
- Linux: `ip link show` in Terminal

**Broadcast address:** Usually your subnet with `.255` at the end.
If your router is `192.168.1.1`, your broadcast is `192.168.1.255`.
If it's `192.168.0.1`, use `192.168.0.255`.

### 4. Enable Wake-on-LAN — BIOS/UEFI

You **must** enable WoL in BIOS before Windows settings matter.

1. Restart the PC and enter BIOS (usually `Delete`, `F2`, or `F10` at boot)
2. Find the **Power Management** or **Advanced** section
3. Look for any of these options and **enable** them:
   - `Wake on LAN` / `Wake on PCI-E`
   - `Power On By PCI-E`
   - `ErP Ready` — set to **Disabled** (ErP cuts power to the NIC and breaks WoL)
4. Save and exit (`F10`)

> Tip: BIOS names vary by manufacturer. If you can't find it, search `[your motherboard model] Wake on LAN BIOS`.

### 5. Enable Wake-on-LAN — Windows

1. Open **Device Manager** (`Win + X` → Device Manager)
2. Expand **Network Adapters** → right-click your Ethernet adapter → **Properties**
3. Go to the **Power Management** tab:
   - Tick **Allow this device to wake the computer**
   - Tick **Only allow a magic packet to wake the computer**
4. Go to the **Advanced** tab:
   - Find **Wake on Magic Packet** → set to **Enabled**
   - Find **Wake on Pattern Match** → set to **Disabled** (optional, reduces false wakes)
5. Click **OK**

### 6. Check for power issues that block WoL

These are the most common reasons WoL stops working even after setup:

#### Fast Startup (most common culprit)
Windows Fast Startup does a hybrid shutdown that can prevent WoL:
1. **Control Panel** → **Power Options** → **Choose what the power buttons do**
2. Click **Change settings that are currently unavailable**
3. **Uncheck** `Turn on fast startup`
4. Save changes

#### Sleep vs. Shutdown
- WoL works from **sleep (S3)** and **hibernate** on most systems
- After a full **shutdown**, WoL may not work depending on your BIOS/NIC
- After a **hard power cut** (unplugged / power outage), WoL will not work until the PC is manually booted once

#### Power settings
- Make sure the PC isn't set to turn off network adapters to save power:
  **Device Manager** → Network Adapter → **Properties** → **Power Management** → uncheck **Allow the computer to turn off this device to save power**

#### Firewall / Router
- WoL magic packets use **UDP port 9** and the broadcast address
- If the PC is on a different subnet or VLAN, magic packets may not reach it — WoL works best on the same local network segment
- Some routers block broadcast traffic; check your router's settings if packets aren't getting through

## Running the Server

```bash
cd ~/wakezilla
python3 app.py
```

Then open **http://localhost:3000** in your browser.

## Auto-start on login (optional)
To have it start automatically when your iMac boots:

1. Open **Automator** → New Document → Application
2. Add action: **Run Shell Script**
3. Paste: `cd ~/wakezilla && python3 app.py`
4. Save it, then add to **System Settings → General → Login Items**

Or use a LaunchAgent (more reliable) — see Apple's launchd documentation.

## Online / Offline Status

Each machine card shows a live status indicator — a pixel dot that tells you whether the machine is reachable on the network.

| Indicator | Meaning |
|-----------|---------|
| 🟢 ONLINE | Machine responded to a ping |
| 🔴 OFFLINE | Machine didn't respond |
| ⚫ NO IP SET | No IP address configured for this machine |

### How to enable it

Add an `"ip"` field to each machine in `machines.json` (or use the in-app config editor):

```json
{
  "id": "gaming-pc",
  "name": "Gaming PC",
  "mac": "AA:BB:CC:DD:EE:FF",
  "broadcast": "192.168.1.255",
  "ip": "192.168.1.50"
}
```

Status is checked on page load and every 30 seconds. After hitting **WAKE**, it re-checks at 15 s and 30 s so you can watch it come online.

### Finding a PC's IP address

- **Windows:** `ipconfig` in Command Prompt → look for **IPv4 Address** under your Ethernet adapter
- It's best to give each PC a **static/reserved IP** in your router settings so the address never changes

### Note on ICMP / ping

Status works by pinging the IP. If a PC doesn't respond to pings even when on, check Windows Firewall:

1. Open **Windows Defender Firewall with Advanced Security**
2. Go to **Inbound Rules**
3. Enable **File and Printer Sharing (Echo Request – ICMPv4-In)** for the **Private** profile

## Shelly smart plug (optional)

Add a `"shelly"` field with the plug's IP to a machine and its card gets a **⏻ PLUG ON/OFF** button:

```json
{
  "id": "work-pc",
  "name": "Work PC",
  "mac": "11:22:33:44:55:66",
  "broadcast": "192.168.1.255",
  "ip": "192.168.1.51",
  "shelly": "192.168.1.60"
}
```

- Works with Gen1 and Gen2+ Shelly plugs over the local network. No cloud is needed. The plug must not have a password set.
- Turning the plug **off cuts power instantly**. Shut the PC down first.
- To make the PC boot when the plug turns **on**, set **Restore on AC Power Loss → Power On** in the BIOS.
- Give the plug a reserved IP in your router so the address never changes.

## Troubleshooting

*Even Godzilla has off days.*

- **PC doesn't wake:** Double-check WoL is enabled in Windows AND BIOS
- **Wrong MAC:** Re-check with `ipconfig /all` on the target PC
- **PC was hard-shutdown:** WoL only works from sleep/hibernate, not after a hard power cut
- **Status always OFFLINE:** Check the IP is correct and that ICMP is allowed through Windows Firewall (see above)
- **Nothing works at all:** Turn it off and on again (the router, not the PC — that's literally the opposite of the point)
# wakezilla
