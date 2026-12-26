#!/usr/bin/env python3
"""Generate a synthetic PCAP that triggers every TetraTrace network detection.

All traffic is fabricated on private/documentation addresses; nothing is sent
on the wire. Usage: python3 make_pcap.py OUTPUT.pcap
"""

import sys

from scapy.all import DNS, DNSQR, IP, TCP, UDP, Ether, Raw, wrpcap

ATTACKER = "10.10.0.66"
SERVER = "10.10.0.20"
CLIENT = "10.10.0.15"
RESOLVER = "10.10.0.53"

packets = []
t = 1_764_000_000.0  # fixed base timestamp so the file is reproducible


def add(pkt):
    global t
    t += 0.01
    # Fixed locally-administered MACs: no ARP lookups, reproducible output.
    frame = Ether(src="02:00:00:00:00:01", dst="02:00:00:00:00:02") / pkt
    frame.time = t  # set on the whole frame: stacking layers resets the time to now
    packets.append(frame)


def tcp_session(src, dst, sport, dport, payloads):
    """Handshake, request/response payloads, teardown."""
    seq_c, seq_s = 1000, 5000
    add(IP(src=src, dst=dst) / TCP(sport=sport, dport=dport, flags="S", seq=seq_c))
    add(IP(src=dst, dst=src) / TCP(sport=dport, dport=sport, flags="SA", seq=seq_s, ack=seq_c + 1))
    seq_c += 1
    seq_s += 1
    add(IP(src=src, dst=dst) / TCP(sport=sport, dport=dport, flags="A", seq=seq_c, ack=seq_s))
    for from_client, data in payloads:
        data = data.encode()
        if from_client:
            add(IP(src=src, dst=dst) / TCP(sport=sport, dport=dport, flags="PA", seq=seq_c, ack=seq_s) / Raw(data))
            seq_c += len(data)
        else:
            add(IP(src=dst, dst=src) / TCP(sport=dport, dport=sport, flags="PA", seq=seq_s, ack=seq_c) / Raw(data))
            seq_s += len(data)
    add(IP(src=src, dst=dst) / TCP(sport=sport, dport=dport, flags="FA", seq=seq_c, ack=seq_s))
    add(IP(src=dst, dst=src) / TCP(sport=dport, dport=sport, flags="FA", seq=seq_s, ack=seq_c + 1))
    add(IP(src=src, dst=dst) / TCP(sport=sport, dport=dport, flags="A", seq=seq_c + 1, ack=seq_s + 1))


# 1. Normal-looking HTTPS traffic (background noise).
for i in range(5):
    tcp_session(CLIENT, "93.184.216.34", 50000 + i, 443, [(True, "\x16\x03\x01 TLS hello")])

# 2. Port scan: SYNs from the attacker to 25 ports, closed ports answer RST.
for port in [21, 22, 23, 25, 53, 80, 110, 135, 139, 143, 443, 445, 993, 995,
             1433, 1723, 3306, 3389, 5432, 5900, 6379, 8080, 8443, 9200, 27017]:
    add(IP(src=ATTACKER, dst=SERVER) / TCP(sport=40000, dport=port, flags="S"))
    add(IP(src=SERVER, dst=ATTACKER) / TCP(sport=port, dport=40000, flags="RA"))

# 3. DNS lookups for random-looking domains that do not exist (DGA-style), NXDOMAIN.
for i, label in enumerate(["qx7tz", "kp2vd9", "zz81mf", "a9rl0q", "h3jw6x", "uv0b2k",
                           "m4ty8e", "lq7c1n", "e0zr5p", "w8nd3s", "f6kj2y", "t1gx9h"]):
    name = f"{label}.example-c2.invalid"
    add(IP(src=CLIENT, dst=RESOLVER) / UDP(sport=53000 + i, dport=53) / DNS(id=i, rd=1, qd=DNSQR(qname=name)))
    add(IP(src=RESOLVER, dst=CLIENT) / UDP(sport=53, dport=53000 + i) /
        DNS(id=i, qr=1, rd=1, ra=1, rcode=3, qd=DNSQR(qname=name)))

# 4. FTP login with cleartext credentials.
tcp_session(CLIENT, SERVER, 51000, 21, [
    (False, "220 TetraTrace test FTP\r\n"),
    (True, "USER analyst\r\n"),
    (False, "331 Password required\r\n"),
    (True, "PASS Summer2026!\r\n"),
    (False, "230 Login successful\r\n"),
    (True, "RETR payroll.xlsx\r\n"),
])

# 5. Telnet session.
tcp_session(CLIENT, SERVER, 51100, 23, [
    (False, "login: "),
    (True, "admin\r\n"),
    (False, "Password: "),
    (True, "admin123\r\n"),
    (False, "Welcome\r\n$ "),
])

# 6. Unencrypted HTTP, including a script download.
tcp_session(CLIENT, SERVER, 51200, 80, [
    (True, "GET /index.html HTTP/1.1\r\nHost: intranet.local\r\nUser-Agent: Mozilla/5.0\r\n\r\n"),
    (False, "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 13\r\n\r\n<h1>Hi</h1>\r\n"),
])
tcp_session(CLIENT, SERVER, 51201, 80, [
    (True, "GET /update/payload.ps1 HTTP/1.1\r\nHost: 10.10.0.20\r\nUser-Agent: WindowsPowerShell/5.1\r\n\r\n"),
    (False, "HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 20\r\n\r\nWrite-Host 'test'\r\n"),
])

wrpcap(sys.argv[1], packets)
print(f"wrote {len(packets)} packets to {sys.argv[1]}")
