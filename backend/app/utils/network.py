"""Network utilities — IP expansion, CIDR parsing."""

import ipaddress
import socket
from typing import List


def expand_subnets(subnets: List[str], max_hosts: int = 65535) -> List[str]:
    """Expand a list of CIDR subnets into individual IP addresses.

    Args:
        subnets: List of CIDR strings (e.g., ["192.168.1.0/24", "10.0.0.0/30"]).
        max_hosts: Maximum number of IPs to return (safety limit).

    Returns:
        Sorted list of IP address strings.
    """
    ips = set()
    for subnet in subnets:
        try:
            net = ipaddress.ip_network(subnet.strip(), strict=False)
            for host in net.hosts():
                ips.add(str(host))
                if len(ips) >= max_hosts:
                    break
        except ValueError:
            continue
        if len(ips) >= max_hosts:
            break

    return sorted(ips, key=lambda ip: socket.inet_aton(ip))


def is_valid_subnet(subnet: str) -> bool:
    """Check if a string is a valid CIDR subnet."""
    try:
        ipaddress.ip_network(subnet, strict=False)
        return True
    except ValueError:
        return False


def get_network_address(subnet: str) -> str:
    """Get the network address of a subnet."""
    net = ipaddress.ip_network(subnet, strict=False)
    return str(net.network_address)


def get_default_gateway(subnet: str) -> str:
    """Guess the default gateway for a subnet (network address + 1)."""
    net = ipaddress.ip_network(subnet, strict=False)
    return str(net.network_address + 1)
