#!/usr/bin/env python3
"""sysinfo - system information reporter (macOS/Linux)."""

import argparse, subprocess, sys, os, platform, time, re, json

SYSCTL = "/usr/sbin/sysctl"

def run(cmd, shell=False):
    try:
        # Fix sysctl path on macOS
        if isinstance(cmd, list) and cmd and cmd[0] == "sysctl":
            cmd = [SYSCTL] + cmd[1:]
        r = subprocess.run(cmd if not shell else cmd, shell=shell, capture_output=True, text=True, timeout=5,
                          env={**os.environ, "PATH": "/usr/sbin:/usr/bin:/bin:/sbin:" + os.environ.get("PATH","")})
        return r.stdout.strip()
    except Exception:
        return ""

def fmt_bytes(b):
    for u in ["B","KB","MB","GB","TB"]:
        if b < 1024:
            return f"{b:.1f}{u}"
        b /= 1024
    return f"{b:.1f}PB"

def cmd_all(args):
    cmd_cpu(args)
    cmd_mem(args)
    cmd_disk(args)
    cmd_net(args)
    cmd_os(args)

def cmd_cpu(args):
    print("\n  ▸ CPU")
    print("  " + "─" * 40)
    if sys.platform == "darwin":
        brand = run(["sysctl", "-n", "machdep.cpu.brand_string"])
        cores_phys = run(["sysctl", "-n", "hw.physicalcpu"])
        cores_log = run(["sysctl", "-n", "hw.logicalcpu"])
        freq = run(["sysctl", "-n", "hw.cpufrequency_max"])
        chip = run(["sysctl", "-n", "machdep.cpu.brand_string"])
        print(f"  Model:         {brand or chip}")
        print(f"  Arch:          {platform.machine()}")
        print(f"  Physical:      {cores_phys} cores")
        print(f"  Logical:       {cores_log} cores")
        if freq:
            print(f"  Max freq:      {int(freq)/1e9:.2f} GHz")
        # Load average
        load = os.getloadavg()
        print(f"  Load avg:      {load[0]:.2f} {load[1]:.2f} {load[2]:.2f} (1/5/15 min)")
        # Uptime
        boot = run(["sysctl", "-n", "kern.boottime"])
        m = re.search(r'sec = (\d+)', boot)
        if m:
            up = int(time.time()) - int(m.group(1))
            days, rem = divmod(up, 86400)
            hours, rem = divmod(rem, 3600)
            mins = rem // 60
            print(f"  Uptime:        {days}d {hours}h {mins}m")
    else:
        with open("/proc/cpuinfo") as f:
            info = f.read()
        model = re.search(r'model name\s*:\s*(.*)', info)
        cores = len(re.findall(r'^processor', info, re.M))
        if model:
            print(f"  Model:         {model.group(1)}")
        print(f"  Cores:         {cores}")
        print(f"  Arch:          {platform.machine()}")
        load = os.getloadavg()
        print(f"  Load avg:      {load[0]:.2f} {load[1]:.2f} {load[2]:.2f}")
    print()

def cmd_mem(args):
    print("  ▸ Memory")
    print("  " + "─" * 40)
    if sys.platform == "darwin":
        total = int(run(["sysctl", "-n", "hw.memsize"]))
        # vm_stat for usage
        vm = run(["vm_stat"])
        page_size = 16384  # Apple Silicon default
        m = re.search(r'page size of (\d+)', vm)
        if m:
            page_size = int(m.group(1))
        def pages(name):
            m2 = re.search(rf'{name}\s*:\s*(\d+)', vm)
            return int(m2.group(1)) * page_size if m2 else 0
        free = pages("Pages free")
        active = pages("Pages active")
        inactive = pages("Pages inactive")
        wired = pages("Pages wired down")
        compressed = pages("Pages occupied by compressor")
        used = active + wired + compressed
        print(f"  Total:         {fmt_bytes(total)}")
        print(f"  Used:          {fmt_bytes(used)} ({used*100/total:.0f}%)")
        print(f"  Free:          {fmt_bytes(free)}")
        print(f"  Active:        {fmt_bytes(active)}")
        print(f"  Wired:         {fmt_bytes(wired)}")
        print(f"  Compressed:    {fmt_bytes(compressed)}")
        # Swap
        swap = run("sysctl -n vm.swapusage", shell=True)
        if swap:
            print(f"  Swap:          {swap}")
    else:
        with open("/proc/meminfo") as f:
            info = f.read()
        def val(key):
            m2 = re.search(rf'{key}:\s*(\d+)', info)
            return int(m2.group(1)) * 1024 if m2 else 0
        total = val("MemTotal")
        free = val("MemFree")
        avail = val("MemAvailable")
        buffers = val("Buffers")
        cached = val("Cached")
        used = total - free - buffers - cached
        print(f"  Total:         {fmt_bytes(total)}")
        print(f"  Used:          {fmt_bytes(used)} ({used*100/total:.0f}%)")
        print(f"  Available:     {fmt_bytes(avail)}")
        print(f"  Cached:        {fmt_bytes(cached)}")
    print()

def cmd_disk(args):
    print("  ▸ Disk")
    print("  " + "─" * 40)
    r = subprocess.run(["df", "-h"], capture_output=True, text=True)
    lines = r.stdout.strip().splitlines()
    print(f"  {'MOUNT':<25} {'SIZE':>6} {'USED':>6} {'AVAIL':>6} {'USE%':>5}")
    for line in lines[1:]:
        parts = line.split()
        if len(parts) >= 6:
            mount = parts[-1]
            # Skip pseudo-filesystems
            if mount.startswith("/dev") or mount.startswith("/System/Volumes"):
                if "TimeMachine" in mount:
                    continue
            if parts[0].startswith("/dev"):
                print(f"  {mount:<25} {parts[1]:>6} {parts[2]:>6} {parts[3]:>6} {parts[4]:>5}")
    print()

def cmd_net(args):
    print("  ▸ Network")
    print("  " + "─" * 40)
    if sys.platform == "darwin":
        # Active interfaces
        ifaces = run("ifconfig -l", shell=True).split()
        for iface in ifaces:
            if iface.startswith("lo"):
                continue
            info = run(["ifconfig", iface])
            if "status: active" not in info and "RUNNING" not in info:
                continue
            ips = re.findall(r'inet (\d+\.\d+\.\d+\.\d+)', info)
            ip6s = re.findall(r'inet6 ([0-9a-f:]+)%', info)
            if not ips and not ip6s:
                continue
            mac = re.search(r'ether ([0-9a-f:]+)', info)
            print(f"  {iface}:")
            if ips:
                print(f"    IPv4:  {', '.join(ips)}")
            if ip6s:
                print(f"    IPv6:  {ip6s[0]}")
            if mac:
                print(f"    MAC:   {mac.group(1)}")
    else:
        info = run(["ip", "-brief", "addr"])
        for line in info.splitlines():
            parts = line.split()
            if len(parts) >= 3 and parts[1] == "UP":
                print(f"  {parts[0]}: {' '.join(parts[2:])}")
    # Default gateway
    if sys.platform == "darwin":
        gw = run("netstat -rn | grep default | head -1 | awk '{print $2}'", shell=True)
    else:
        gw = run("ip route | grep default | awk '{print $3}'", shell=True)
    if gw:
        print(f"  Gateway:     {gw}")
    # DNS
    dns = run("cat /etc/resolv.conf 2>/dev/null | grep nameserver | awk '{print $2}'", shell=True)
    if dns:
        print(f"  DNS:         {dns.replace(chr(10), ', ')}")
    print()

def cmd_os(args):
    print("  ▸ Operating System")
    print("  " + "─" * 40)
    if sys.platform == "darwin":
        ver = run(["sw_vers", "-productVersion"])
        build = run(["sw_vers", "-buildVersion"])
        name = run(["sw_vers", "-productName"])
        print(f"  OS:            {name} {ver} ({build})")
    else:
        pretty = run("cat /etc/os-release 2>/dev/null | grep PRETTY_NAME | cut -d= -f2 | tr -d '\"'", shell=True)
        print(f"  OS:            {pretty or platform.platform()}")
    print(f"  Kernel:        {platform.release()}")
    print(f"  Python:        {platform.python_version()}")
    print(f"  Hostname:      {platform.node()}")
    print(f"  User:          {os.environ.get('USER', '?')}")
    print(f"  Shell:         {os.environ.get('SHELL', '?')}")
    print(f"  Terminal:       {os.environ.get('TERM', '?')}")
    print()

def main():
    p = argparse.ArgumentParser(description="System information reporter")
    sp = p.add_subparsers(dest="cmd")

    sp.add_parser("all", help="Full system report").set_defaults(func=cmd_all)
    sp.add_parser("cpu", help="CPU info").set_defaults(func=cmd_cpu)
    sp.add_parser("mem", help="Memory info").set_defaults(func=cmd_mem)
    sp.add_parser("disk", help="Disk usage").set_defaults(func=cmd_disk)
    sp.add_parser("net", help="Network info").set_defaults(func=cmd_net)
    sp.add_parser("os", help="OS info").set_defaults(func=cmd_os)

    args = p.parse_args()
    if not args.cmd:
        args.func = cmd_all
    args.func(args)

if __name__ == "__main__":
    main()
