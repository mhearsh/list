"""Single entry point for changing the IOC lists.

  iocs.py add INPUT --source S [--tlp clear] [--level High] [--date D] [--write]
  iocs.py tidy [--write]

INPUT is a MISP CSV, a CERT-IL CSV or free text. Without --write nothing changes.
"""
import argparse
import csv
import datetime
import io
import ipaddress
import re
import sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit

FILES = {"ip": "Bad_IP_Address.txt", "domain": "FQDN_list.txt", "md5": "MD5_list.txt",
         "sha1": "SHA1_list.txt", "sha256": "SHA256_list.txt"}
# Firewalls are linked to these five files by URL, so values without a list of their own go to FQDN_list.txt
LIST_OF = {"url": "domain", "email": "domain"}
HEADER_LINES = 11
# Assumed FortiGate external-feed entry limit; warn early
FEED_LIMIT = 131072
HASHES = {32: "md5", 40: "sha1", 64: "sha256"}
DOMAIN = re.compile(r"(?=.{4,253}$)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.)+(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})")
FILE_EXT = {"exe", "dll", "ps1", "bat", "cmd", "vbs", "js", "html", "htm", "php", "txt", "dat", "pdf", "doc",
            "docx", "docm", "xls", "xlsx", "xlsm", "lnk", "msi", "apk", "iso", "rar", "7z", "png", "jpg", "json", "csv"}
# Shared Cloudflare edge ranges (https://www.cloudflare.com/ips-v4): one address serves many sites
CLOUDFLARE = [ipaddress.ip_network(n) for n in (
    "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22", "141.101.64.0/18",
    "108.162.192.0/18", "190.93.240.0/20", "188.114.96.0/20", "197.234.240.0/22", "198.41.128.0/17",
    "162.158.0.0/15", "104.16.0.0/13", "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22")]
PUBLIC_DNS = {"1.1.1.1", "1.0.0.1", "8.8.8.8", "8.8.4.4", "9.9.9.9"}


def load_allowlist(path=".github/allowlist-domains.txt"):
    rows = [r.strip().lower() for r in Path(path).read_text().splitlines() if r.strip() and not r.startswith("#")]
    return {r[1:] for r in rows if r[0] == "="}, {r for r in rows if r[0] != "="}


def refang(v):
    v = v.strip().strip("\"'“”‘’<>,;").strip()
    v = re.sub(r"\[\.\]|\(\.\)|\{\.\}|\[dot\]", ".", v, flags=re.I)
    v = v.replace("[:]", ":").replace("[://]", "://").replace("[//]", "//").replace("[@]", "@").replace("[/]", "/")
    return re.sub(r"^h(?:xx|tt)p(s?)://", r"http\1://", v, flags=re.I)


def ip_problem(value):
    ip = ipaddress.ip_address(value)
    if not ip.is_global or ip.is_multicast:
        return "private or reserved address"
    if value in PUBLIC_DNS:
        return "public DNS resolver"
    if ip.version == 4 and any(ip in n for n in CLOUDFLARE):
        return "shared Cloudflare address"
    return None


def domain_problem(value, allow):
    exact, suffix = allow
    if value in exact or any(value == s or value.endswith("." + s) for s in suffix):
        return "legitimate or shared service (allowlist)"
    return None


def classify(raw, allow):
    """Return (kind, normalized value, problem). kind is None when the value is not an IOC."""
    v = refang(raw)
    if not v:
        return None, v, "empty"
    if re.fullmatch(r"[0-9a-fA-F]+", v) and len(v) in HASHES:
        return HASHES[len(v)], v.lower(), None
    if "://" in v or re.match(r"[^/@\s]+\.[^/@\s]+/\S", v):
        try:
            ipaddress.ip_network(v, strict=False)
            return None, v, "address range: list single addresses"
        except ValueError:
            pass
        parts = urlsplit(v if "://" in v else "http://" + v)
        if parts.scheme not in ("http", "https", "ftp") or not parts.hostname or re.search(r"\s", v):
            return None, v, "malformed URL"
        if not parts.path.strip("/") and not parts.query:
            return classify(parts.hostname, allow)
        return "url", v, None
    host = re.sub(r"^(\d+(?:\.\d+){3}):\d+$", r"\1", v)
    try:
        ip = str(ipaddress.ip_address(host))
        return "ip", ip, ip_problem(ip)
    except ValueError:
        pass
    if v.count("@") == 1:
        user, _, dom = v.lower().partition("@")
        if user and DOMAIN.fullmatch(dom):
            return "email", v.lower(), None
        return None, v, "malformed email"
    v = re.sub(r":\d+$", "", v).lower().rstrip(".").removeprefix("*.")
    if not v.isascii():
        try:
            v = v.encode("idna").decode()
        except UnicodeError:
            return None, v, "malformed domain"
    if v.rsplit(".", 1)[-1] in FILE_EXT:
        return None, v, "file name"
    if DOMAIN.fullmatch(v):
        return "domain", v, domain_problem(v, allow)
    return None, v, "not an IP, domain, URL, email or hash"


def url_host(url, allow):
    """The IOC to block for systems that cannot match a full URL, or None when the host is shared."""
    kind, value, problem = classify(urlsplit(url if "://" in url else "http://" + url).hostname, allow)
    return (kind, value) if kind in ("ip", "domain") and not problem else None


def parse(text):
    """Return ([values], [skipped notes])."""
    lines = text.lstrip("\ufeff").strip().splitlines()
    head = lines[0].lower() if lines else ""
    if "," in head and "value" in head and "type" in head or "," in head and "sha256" in head and "md5" in head:
        text = re.sub("[“”]", '"', "\n".join(lines))
        rows = csv.DictReader(io.StringIO(text))
        values, notes = [], []
        for row in rows:
            if "value" in row:
                if (row.get("to_ids") or "1").strip() == "0":
                    notes.append(f"{row['value']} (to_ids=0)")
                    continue
                values += [p for p in row["value"].split("|") if p] if "|" in (row.get("type") or "") else [row["value"]]
            else:
                values += [row[c] for c in ("md5", "sha1", "sha256", "domain", "ip", "ipPort", "url") if row.get(c)]
        return [v.strip() for v in values if v and v.strip()], notes
    values, notes = [], []
    for token in re.split(r"[\s|]+|,(?=\s|$)|;", text):
        token = refang(token).lstrip("([").rstrip(").]:,")
        if not re.search(r"[.:]", token) and not (re.fullmatch(r"[0-9a-fA-F]+", token) and len(token) in HASHES):
            continue
        if "/" not in token and token.rsplit(".", 1)[-1].lower() in FILE_EXT:
            notes.append(f"{token} (file name)")
            continue
        values.append(token)
    return values, notes


def read(kind):
    path = Path(FILES[kind])
    lines = path.read_text(encoding="utf-8").splitlines()
    return lines[:HEADER_LINES], lines[HEADER_LINES:]


def is_value(line):
    return bool(line.strip()) and not line.lstrip().startswith("#")


def write(kind, header, body):
    Path(FILES[kind]).write_text("\n".join(header + body).rstrip("\n") + "\n", encoding="utf-8")


def block(comments, values):
    return ["", *comments, "", *values, ""] if values else []


def report_sizes():
    for kind, name in FILES.items():
        n = sum(map(is_value, read(kind)[1]))
        print(f"  {name}: {n}")
        if n > FEED_LIMIT * 0.95:
            print(f"::warning::{name} has {n} entries, close to the {FEED_LIMIT} feed limit")


def add(text, comments, save):
    allow = load_allowlist()
    values, notes = parse(text)
    data = {k: read(k) for k in FILES}
    known = {k: {line.strip() for line in body if is_value(line)} for k, (_, body) in data.items()}
    new, dup, bad = defaultdict(list), set(), dict.fromkeys(notes, "skipped")

    def put(kind, value):
        kind = LIST_OF.get(kind, kind)
        if value in known[kind]:
            if value not in new[kind]:
                dup.add(value)
            return
        known[kind].add(value)
        new[kind].append(value)

    for raw in values:
        kind, value, problem = classify(raw, allow)
        if kind is None or problem:
            bad[value] = problem
            continue
        put(kind, value)
        if kind == "url":
            host = url_host(value, allow)
            if host:
                put(*host)
    for kind, name in FILES.items():
        if new[kind]:
            print(f"{name}: +{len(new[kind])}")
            for v in new[kind][:200]:
                print(f"    {v}")
    print(f"new: {sum(map(len, new.values()))}, duplicates skipped: {len(dup)}, rejected: {len(bad)}")
    for v in sorted(dup)[:200]:
        print(f"    duplicate: {v}")
    for v, why in list(bad.items())[:200]:
        print(f"    rejected: {str(v)[:150]!r} - {why}")
    if save:
        for kind, vals in new.items():
            if vals:
                header, body = data[kind]
                write(kind, header, block(comments, vals) + body)
    return new


def tidy(save):
    """Remove duplicates and bad values, and move values that are in the wrong list."""
    allow = load_allowlist()
    data = {k: read(k) for k in FILES}
    keep, moved, log, seen = {}, defaultdict(list), [], defaultdict(set)
    for kind, (_, body) in data.items():
        out, comments = [], []
        for line in body:
            if not is_value(line):
                if line.strip():
                    if out and out[-1].startswith("#"):
                        comments.append(line)
                    else:
                        comments = [line]
                out.append(line)
                continue
            raw = line.strip()
            actual, value, problem = classify(raw, allow)
            if kind == "domain" and "/" in raw and actual in ("url", "domain", "ip"):
                actual, value, problem = kind, raw, None
            actual = LIST_OF.get(actual, actual)
            if actual is None or problem:
                log.append(f"{FILES[kind]}: dropped {raw[:120]!r} - {problem}")
            elif actual != kind:
                moved[actual].append((tuple(comments), value))
                log.append(f"{FILES[kind]}: moved {raw[:120]!r} to {FILES[actual]}")
            elif value in seen[kind]:
                log.append(f"{FILES[kind]}: duplicate {raw[:120]!r}")
            else:
                seen[kind].add(value)
                out.append(value)
                if value != raw:
                    log.append(f"{FILES[kind]}: normalized {raw[:120]!r}")
        keep[kind] = out
    for kind, items in moved.items():
        groups = defaultdict(list)
        for comments, value in items:
            if value not in seen[kind]:
                seen[kind].add(value)
                groups[comments].append(value)
        for comments, vals in groups.items():
            keep[kind] = block(comments, vals) + keep[kind]
    print(f"tidy: {len(log)} change(s)")
    for entry in log[:300]:
        print("  " + entry)
    if save:
        for kind, (header, body) in data.items():
            if keep[kind] != body:
                write(kind, header, keep[kind])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("input")
    a.add_argument("--source", required=True)
    a.add_argument("--tlp", default="")
    a.add_argument("--level", default="")
    a.add_argument("--date", default=datetime.date.today().isoformat())
    a.add_argument("--allow-restricted", action="store_true", help="the owner approved publishing TLP:AMBER/RED")
    t = sub.add_parser("tidy")
    for s in (a, t):
        s.add_argument("--write", action="store_true")
    o = p.parse_args()
    if o.cmd == "tidy":
        tidy(o.write)
    else:
        text = Path(o.input).read_text(encoding="utf-8-sig", errors="replace")
        tlps = set(re.findall(r"(?:tlp:\s*|,\"?)(amber|red)\b", text + " tlp:" + o.tlp.removeprefix("TLP:"), re.I))
        if tlps and o.write and not o.allow_restricted:
            sys.exit("Refused: TLP:AMBER/RED data and this repository is public. Ask the owner first.")
        details = " / ".join(x for x in (f"TLP:{o.tlp.upper()}" if o.tlp else "", f"Threat Level: {o.level}" if o.level else "") if x)
        add(text, [f"# {re.sub(chr(92) + 's+', ' ', o.source)}", *([f"# {details}"] if details else []), f"# {o.date}"], o.write)
    report_sizes()


if __name__ == "__main__":
    main()
