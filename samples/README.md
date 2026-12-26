# TetraTrace test samples

Test files for the four workers. Everything except the memory image is synthetic and
harmless, and can be regenerated with `./generate.sh` (instructions at the top of the
script). Upload a file, create a workflow, add the matching TetraTrace task and use the
settings below.

## Disk (Sleuth Kit)

| File | Task settings | Expected result |
|------|---------------|-----------------|
| `disk/evidence-mbr-disk.img` | (none: default `auto`) | Partition table, then the Ext4 filesystem in the Linux partition at sector 2048 |
| `disk/evidence-ext4.img` | Command `fsstat` | Ext4, volume name `EVIDENCE` |
| `disk/evidence-ext4.img` | Command `fls`, Arguments `-r -p` | Full file tree; `home/alice/Documents/passwords.csv` is marked deleted (`r/r * 23`) |
| `disk/evidence-ext4.img` | Command `istat`, Arguments `23` | Metadata for the deleted `passwords.csv` |
| `disk/evidence-mbr-disk.img` | Command `mmls` | DOS partition table, Linux partition starting at sector 2048 |
| `disk/evidence-mbr-disk.img` | Command `fsstat` (no offset) | **FAILED** (the task stamp reads Failed): "Cannot determine file system type" (shows the error handling) |
| `disk/evidence-mbr-disk.img` | Command `fls`, Arguments `-o 2048 -r` | Same tree as the ext4 image, read from inside the partition |

Story in the image: `var/log/auth.log` shows 30 failed root logins from `10.10.0.66`,
then a successful login as `alice`; `.bash_history` downloads `payload.ps1`; a
credentials file was deleted.

## Network (TShark)

| File | Task settings | Expected result |
|------|---------------|-----------------|
| `network/suspicious-traffic.pcap` | (none) | Overall risk **HIGH**, 5 findings: port scan by `10.10.0.66` (25 ports), NXDOMAIN burst for `10.10.0.15` with example domains, FTP, Telnet and HTTP cleartext traffic |
| `network/suspicious-traffic.pcap` | Filter `ftp` | 6 FTP packets analysed, 1 finding (FTP), risk MEDIUM |
| `network/suspicious-traffic.pcap` | Filter `dns` | 24 DNS packets analysed, 1 finding (NXDOMAIN burst), risk MEDIUM |

The FTP session sends `USER analyst` / `PASS Summer2026!` in cleartext. The report only
counts FTP packets, so show the credentials by opening the PCAP in Wireshark (or
`tshark -r suspicious-traffic.pcap -Y ftp.request`).

All addresses are private and the domains use the reserved `.invalid` TLD.

## Malware (YARA)

| File | Rules | Expected result |
|------|-------|-----------------|
| `malware/eicar-test.txt` (created by `./generate.sh`, not in git) | Default (blank) | `EICAR_Test_File` |
| `malware/benign-test.exe` | Default | `Windows_PE_Executable`, `Suspicious_Process_Injection_APIs`, plus PE metadata: sections, imports, compile time 2026-11-20 |
| `malware/suspicious-script.txt` | Default | `Suspicious_Download_And_Execute` |
| `malware/clean-document.txt` | Default | No matches |
| `malware/yara-test-sample.txt` | Custom rule below | `TetraTrace_Test` |

Custom rule for the demo:

```
rule TetraTrace_Test
{
    strings:
        $a = "TETRATRACE_TEST_STRING"
    condition:
        $a
}
```

`eicar-test.txt` contains the industry-standard antivirus test string. It is harmless,
but antivirus software (including on a presentation laptop) will flag or quarantine it.
`benign-test.exe` only prints a message; the API names are stored as plain text and are
never called (source: `src/benign_pe.c`). Its compile time is set deliberately, which is
also a good talking point: PE timestamps are written by the author and can be faked.

## Memory (Volatility 3)

`memory/winxp-sp3.vmem` is a real Windows XP SP3 memory image (512 MB). It is too large
for git, so it is not in the repository: put your copy in `samples/memory/`. It is not synthetic: a usable RAM image can't be fabricated,
because Volatility needs the real kernel structures. It appears to be the public
practice sample `cridex.vmem`, which contains the Cridex banking trojan.

**One click:** leave the plugin field blank. The task produces a triage summary (verdict
**SUSPICIOUS**: likely code injection in `explorer.exe` PID 1484 and `reader_sl.exe` PID
1640) plus a full report for each plugin below. It takes about 30 seconds.

Individual plugins, set in the task's settings (gear icon on the task card):

| Plugin | Arguments | Expected result |
|--------|-----------|-----------------|
| `windows.info.Info` | | OS details: XP SP3 (build 2600), 32-bit PAE, system time 2012-07-22 |
| `windows.pslist.PsList` | | 17 processes |
| `windows.pstree.PsTree` | | `reader_sl.exe` (PID 1640) is a child of `explorer.exe` (PID 1484) |
| `windows.cmdline.CmdLine` | | Command line for every process |
| `windows.malfind.Malfind` | `--pid 1640 1484` | Injected executable code (`MZ` header in RWX private memory) in both processes |

Notes:
- Plugin names are case-insensitive in TetraTrace (`windows.info.info` works).
- `windows.netscan.NetScan` only supports Vista and later, so it **fails on this XP
  image**. Volatility 3 has no network plugin for XP.
- The first Windows run downloads symbol tables, so the memory worker needs internet.
- The "No metadata file found alongside VMEM file" warning in the report is harmless.
