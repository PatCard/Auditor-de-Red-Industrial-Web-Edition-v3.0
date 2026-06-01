"""OS abstraction layer — platform detection and command building.

Detects whether we're on Linux or Windows and provides the correct
command-line arguments for external tools (ping, traceroute, nmap, etc.).
"""

import os
import platform
import shutil
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class ToolPaths:
    """Platform-aware paths and command builders for network tools."""

    nmap: str = "nmap"
    iperf3: str = "iperf3"
    tshark: str = "tshark"
    ping: str = "ping"
    tracert: str = "traceroute"
    arp: str = "arp"

    is_windows: bool = field(default_factory=lambda: platform.system() == "Windows")

    def __post_init__(self):
        if self.is_windows:
            self.tracert = "tracert"
            self.arp_cmd = ["arp", "-a"]
        else:
            self.tracert = "traceroute"
            self.arp_cmd = ["arp", "-n"]

    def ping_cmd(self, target: str, count: int = 1, timeout: float = 2.0) -> List[str]:
        """Build ping command for the current platform.

        Linux: ping -c 1 -W 2 <target>
        Windows: ping -n 1 -w 2000 <target>
        """
        if self.is_windows:
            return [
                self.ping, "-n", str(count),
                "-w", str(int(timeout * 1000)),
                target,
            ]
        else:
            return [
                self.ping, "-c", str(count),
                "-W", str(int(timeout)),
                target,
            ]

    def ping_flood_cmd(self, target: str, count: int = 10) -> List[str]:
        """Fast ping (flood mode on Linux)."""
        if self.is_windows:
            return [self.ping, "-n", str(count), "-w", "1000", target]
        else:
            return [self.ping, "-c", str(count), "-W", "1", "-i", "0.2", target]

    def tracert_cmd(self, target: str, max_hops: int = 15, timeout: int = 2) -> List[str]:
        """Build traceroute command.

        Linux: traceroute -n -m 15 -w 2 <target>
        Windows: tracert -d -h 15 -w 2000 <target>
        """
        if self.is_windows:
            return [
                "tracert", "-d", "-h", str(max_hops),
                "-w", str(timeout * 1000), target,
            ]
        else:
            return [
                "traceroute", "-n", "-m", str(max_hops),
                "-w", str(timeout), target,
            ]

    def pathping_cmd(self, target: str, max_hops: int = 10) -> List[str]:
        """Build pathping command (Windows) or mtr (Linux)."""
        if self.is_windows:
            return [
                "pathping", "-n", "-q", "25", "-w", "1000",
                "-h", str(max_hops), target,
            ]
        else:
            # Use mtr if available, fallback to traceroute
            if shutil.which("mtr"):
                return ["mtr", "-n", "-r", "-c", "10", target]
            return self.tracert_cmd(target, max_hops)

    def nmap_os_detect_cmd(self, target: str) -> List[str]:
        """Nmap OS detection command."""
        return [
            self.nmap, "-O", "--osscan-guess", "-n",
            target, "--host-timeout", "15s",
        ]

    def nmap_port_scan_cmd(
        self, target: str, ports: str, extra_args: Optional[List[str]] = None
    ) -> List[str]:
        """Nmap service version scan with grepable output."""
        args = [
            self.nmap, "-sV", "--open",
            "-p", ports,
            "--host-timeout", "30s",
            "--max-retries", "1",
            "-T4",
            "-oG", "-",  # grepable output to stdout
            target,
        ]
        if extra_args:
            args.extend(extra_args)
        return args

    def nmap_nse_cmd(self, target: str, script: str, port: str, extra_args: Optional[List[str]] = None) -> List[str]:
        """Nmap NSE script command."""
        args = [
            self.nmap, "-p", port,
            "--script", script,
            target,
            "--host-timeout", "20s",
            "-T4",
        ]
        if extra_args:
            args.extend(extra_args)
        return args

    def iperf3_tcp_cmd(self, server: str, duration: int = 30, parallel: int = 4) -> List[str]:
        """iPerf3 TCP test command."""
        return [
            self.iperf3, "-c", server,
            "-t", str(duration),
            "-i", "5",
            "-P", str(parallel),
            "-J",  # JSON output
        ]

    def iperf3_udp_cmd(self, server: str, bandwidth: str = "100M", duration: int = 20) -> List[str]:
        """iPerf3 UDP test command."""
        return [
            self.iperf3, "-c", server,
            "-u", "-b", bandwidth,
            "-t", str(duration),
            "-i", "5",
            "-J",
        ]

    def tshark_capture_cmd(self, interface: str, duration: int, output_file: str) -> List[str]:
        """TShark capture command."""
        return [
            self.tshark, "-i", interface,
            "-a", f"duration:{duration}",
            "-w", output_file,
            "-q",
        ]

    def tshark_analyze_cmd(self, capture_file: str, display_filter: str) -> List[str]:
        """TShark analysis command with display filter."""
        return [
            self.tshark, "-r", capture_file,
            "-Y", display_filter,
            "-q",
        ]

    def tshark_protocol_stats_cmd(self, capture_file: str) -> List[str]:
        """TShark protocol hierarchy statistics."""
        return [
            self.tshark, "-r", capture_file,
            "-q", "-z", "io,phs",
        ]

    def find_tool(self, tool_name: str) -> Optional[str]:
        """Find a tool's path, checking common locations."""
        candidates = [shutil.which(tool_name)]

        if self.is_windows:
            windows_paths = {
                "nmap": [
                    r"C:\Program Files (x86)\Nmap\nmap.exe",
                    r"C:\Program Files\Nmap\nmap.exe",
                ],
                "iperf3": [
                    r"C:\Program Files\iperf3\iperf3.exe",
                    r"C:\iperf3\iperf3.exe",
                ],
                "tshark": [
                    r"C:\Program Files\Wireshark\tshark.exe",
                    r"C:\Program Files (x86)\Wireshark\tshark.exe",
                ],
            }
            candidates.extend(windows_paths.get(tool_name, []))

        for c in candidates:
            if c and (os.path.isfile(c) or shutil.which(c)):
                return c
        return None

    def verify_all_tools(self) -> dict:
        """Check availability of all required tools."""
        tools = {}
        for name in ["nmap", "iperf3", "tshark", "ping"]:
            path = self.find_tool(name)
            tools[name] = {
                "available": path is not None,
                "path": path,
                "version": self._get_version(name) if path else None,
            }
        return tools

    def _get_version(self, tool: str) -> Optional[str]:
        """Try to get a tool's version string."""
        import subprocess
        version_flags = {
            "nmap": ["--version"],
            "iperf3": ["--version"],
            "tshark": ["--version"],
        }
        if tool not in version_flags:
            return None
        try:
            r = subprocess.run(
                [self.find_tool(tool)] + version_flags[tool],
                capture_output=True, text=True, timeout=5,
            )
            return r.stdout.split("\n")[0][:100] if r.stdout else None
        except Exception:
            return None


# Singleton
tools = ToolPaths()
