from sysinfo import get_info, get_loadavg, format_info
info = get_info()
assert "hostname" in info
assert "platform" in info
assert info["cpu_count"] >= 1
assert len(info["python_version"]) > 0
text = format_info()
assert "hostname" in text
print("sysinfo tests passed")
