#!/usr/bin/env python3
"""sysinfo - Quick system information summary.

One file. Zero deps. Knows your machine.

Usage:
  sysinfo.py              → full summary
  sysinfo.py --json       → JSON output
  sysinfo.py cpu          → CPU info only
  sysinfo.py mem          → memory only
  sysinfo.py disk         → disk usage
  sysinfo.py net          → network interfaces
"""

import argparse
import json
import os
import platform
import re
import socket
import subprocess
import sys
import time


def run(cmd: str) -> str:
    try:
        env = os.environ.copy()
        env["PATH"] = "/usr/sbin:/usr/bin:/bin:/sbin:" + env.get("PATH", "")
        r = subprocess.run(cmd.split(), capture_output=True, text=True, timeout=5, env=env)
        return r.stdout.strip()
    except Exception:
        return ""


def get_os_info() -> dict:
    info = {
        "system": platform.system(),
        "release": platform.release(),
        "version": platform.version(),
        "machine": platform.machine(),
        "hostname": socket.gethostname(),
        "python": platform.python_version(),
    }
    # macOS specific
    if platform.system() == "Darwin":
        sw = run("sw_vers -productVersion")
        if sw:
            info["macos_version"] = sw
    # Linux specific
    elif platform.system() == "Linux":
        try:
            with open("/etc/os-release") as f:
                for line in f:
                    if line.startswith("PRETTY_NAME="):
                        info["distro"] = line.split("=", 1)[1].strip().strip('"')
                        break
        except FileNotFoundError:
            pass
    return info


def get_cpu_info() -> dict:
    info = {"arch": platform.machine()}

    if platform.system() == "Darwin":
        brand = run("sysctl -n machdep.cpu.brand_string")
        cores = run("sysctl -n hw.ncpu")
        if brand:
            info["model"] = brand
        if cores:
            info["cores"] = int(cores)
    elif platform.system() == "Linux":
        try:
            with open("/proc/cpuinfo") as f:
                for line in f:
                    if "model name" in line:
                        info["model"] = line.split(":")[1].strip()
                        break
            info["cores"] = os.cpu_count() or 0
        except FileNotFoundError:
            info["cores"] = os.cpu_count() or 0

    # Load average
    try:
        load = os.getloadavg()
        info["load_avg"] = [round(x, 2) for x in load]
    except (OSError, AttributeError):
        pass

    return info


def get_memory() -> dict:
    if platform.system() == "Darwin":
        out = run("sysctl -n hw.memsize")
        total = int(out) if out else 0
        # Get used from vm_stat
        vm = run("vm_stat")
        page_size = 16384  # default
        m = re.search(r'page size of (\d+)', vm)
        if m:
            page_size = int(m.group(1))
        free_pages = 0
        for line in vm.split('\n'):
            if 'Pages free' in line:
                m = re.search(r'(\d+)', line.split(':')[1])
                if m:
                    free_pages += int(m.group(1))
            if 'Pages inactive' in line:
                m = re.search(r'(\d+)', line.split(':')[1])
                if m:
                    free_pages += int(m.group(1))
        free = free_pages * page_size
        return {"total_gb": round(total / 1e9, 1), "free_gb": round(free / 1e9, 1),
                "used_gb": round((total - free) / 1e9, 1)}
    elif platform.system() == "Linux":
        try:
            with open("/proc/meminfo") as f:
                mem = {}
                for line in f:
                    parts = line.split()
                    if parts[0] in ("MemTotal:", "MemAvailable:", "MemFree:"):
                        mem[parts[0].rstrip(':')] = int(parts[1]) * 1024
            total = mem.get("MemTotal", 0)
            avail = mem.get("MemAvailable", mem.get("MemFree", 0))
            return {"total_gb": round(total / 1e9, 1), "free_gb": round(avail / 1e9, 1),
                    "used_gb": round((total - avail) / 1e9, 1)}
        except FileNotFoundError:
            pass
    return {}


def get_disk() -> list[dict]:
    disks = []
    if platform.system() in ("Darwin", "Linux"):
        out = run("df -h")
        for line in out.split('\n')[1:]:
            parts = line.split()
            if len(parts) >= 6 and (parts[0].startswith('/') or parts[0] == 'tmpfs'):
                mount = parts[-1]
                if mount.startswith('/System') or mount.startswith('/private'):
                    continue
                disks.append({
                    "mount": mount,
                    "size": parts[1],
                    "used": parts[2],
                    "avail": parts[3],
                    "pct": parts[4],
                })
    return disks


def get_uptime() -> str:
    if platform.system() == "Darwin":
        out = run("sysctl -n kern.boottime")
        m = re.search(r'sec = (\d+)', out)
        if m:
            boot = int(m.group(1))
            secs = int(time.time()) - boot
            days = secs // 86400
            hours = (secs % 86400) // 3600
            return f"{days}d {hours}h"
    elif platform.system() == "Linux":
        try:
            with open("/proc/uptime") as f:
                secs = int(float(f.read().split()[0]))
                days = secs // 86400
                hours = (secs % 86400) // 3600
                return f"{days}d {hours}h"
        except FileNotFoundError:
            pass
    return "unknown"


def get_network() -> list[dict]:
    interfaces = []
    try:
        import ipaddress
        out = run("ifconfig") if platform.system() == "Darwin" else run("ip -o addr show")
        if platform.system() == "Darwin":
            current = None
            for line in out.split('\n'):
                m = re.match(r'^(\w+):', line)
                if m:
                    current = m.group(1)
                if current and 'inet ' in line:
                    m = re.search(r'inet (\d+\.\d+\.\d+\.\d+)', line)
                    if m and not m.group(1).startswith('127.'):
                        interfaces.append({"name": current, "ip": m.group(1)})
    except Exception:
        pass
    return interfaces


def print_summary(as_json: bool = False):
    data = {
        "os": get_os_info(),
        "cpu": get_cpu_info(),
        "memory": get_memory(),
        "disk": get_disk(),
        "uptime": get_uptime(),
        "network": get_network(),
    }

    if as_json:
        print(json.dumps(data, indent=2))
        return

    os_info = data["os"]
    cpu = data["cpu"]
    mem = data["memory"]

    print(f"  Host:     {os_info['hostname']}")
    sys_str = os_info.get('macos_version') or os_info.get('distro') or f"{os_info['system']} {os_info['release']}"
    print(f"  OS:       {sys_str} ({os_info['machine']})")
    print(f"  Uptime:   {data['uptime']}")
    if cpu.get('model'):
        print(f"  CPU:      {cpu['model']}")
    print(f"  Cores:    {cpu.get('cores', '?')}")
    if cpu.get('load_avg'):
        print(f"  Load:     {' '.join(str(x) for x in cpu['load_avg'])}")
    if mem:
        print(f"  Memory:   {mem.get('used_gb', '?')}GB / {mem.get('total_gb', '?')}GB")
    for d in data["disk"][:3]:
        print(f"  Disk:     {d['mount']} — {d['used']}/{d['size']} ({d['pct']})")
    for n in data["network"][:3]:
        print(f"  Network:  {n['name']} — {n['ip']}")


def main():
    parser = argparse.ArgumentParser(description="System information summary")
    parser.add_argument("section", nargs="?", choices=["cpu", "mem", "disk", "net", "os"])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    if args.section:
        funcs = {"cpu": get_cpu_info, "mem": get_memory, "disk": get_disk,
                 "net": get_network, "os": get_os_info}
        data = funcs[args.section]()
        print(json.dumps(data, indent=2))
    else:
        print_summary(args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
