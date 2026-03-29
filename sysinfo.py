#!/usr/bin/env python3
"""System information gatherer. Zero dependencies."""
import os, sys, platform, socket

def get_info():
    info = {
        "hostname": socket.gethostname(),
        "platform": platform.system(),
        "platform_release": platform.release(),
        "platform_version": platform.version(),
        "architecture": platform.machine(),
        "processor": platform.processor(),
        "python_version": platform.python_version(),
        "cwd": os.getcwd(),
        "user": os.environ.get("USER", os.environ.get("USERNAME", "unknown")),
        "home": os.path.expanduser("~"),
        "cpu_count": os.cpu_count(),
        "pid": os.getpid(),
    }
    try:
        info["fqdn"] = socket.getfqdn()
    except Exception:
        pass
    return info

def get_loadavg():
    try:
        return os.getloadavg()
    except (OSError, AttributeError):
        return None

def get_uptime():
    """Get system uptime in seconds (Linux/macOS)."""
    try:
        import subprocess
        out = subprocess.check_output(["uptime"], text=True).strip()
        return out
    except Exception:
        return None

def format_info():
    lines = []
    for k, v in get_info().items():
        lines.append(f"{k:>20}: {v}")
    load = get_loadavg()
    if load:
        lines.append(f"{'load_avg':>20}: {load[0]:.2f} {load[1]:.2f} {load[2]:.2f}")
    return "\n".join(lines)

if __name__ == "__main__":
    print(format_info())
