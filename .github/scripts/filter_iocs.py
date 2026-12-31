"""Drop feed lines that are not usable IOCs: filter_iocs.py TYPE FILE (in place)."""
import ipaddress
import re
import sys

HASH_LEN = {"md5": 32, "sha1": 40, "sha256": 64}
DOMAIN = re.compile(r"(?=.{4,253}$)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.)+(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})")
# Shared Cloudflare edge ranges (https://www.cloudflare.com/ips-v4): one address serves many sites
CLOUDFLARE = [ipaddress.ip_network(n) for n in (
    "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22", "141.101.64.0/18",
    "108.162.192.0/18", "190.93.240.0/20", "188.114.96.0/20", "197.234.240.0/22", "198.41.128.0/17",
    "162.158.0.0/15", "104.16.0.0/13", "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22")]
PUBLIC_DNS = {"1.1.1.1", "1.0.0.1", "8.8.8.8", "8.8.4.4", "9.9.9.9"}


def load_allowlist(path=".github/allowlist-domains.txt"):
    with open(path) as f:
        rows = [r.strip().lower() for r in f if r.strip() and not r.startswith("#")]
    return {r[1:] for r in rows if r[0] == "="}, {r for r in rows if r[0] != "="}


def usable(kind, value, exact=frozenset(), suffix=frozenset()):
    if kind in HASH_LEN:
        return bool(re.fullmatch("[0-9a-f]{%d}" % HASH_LEN[kind], value))
    if kind == "ip":
        try:
            ip = ipaddress.ip_address(value)
        except ValueError:
            return False
        return ip.is_global and value not in PUBLIC_DNS and not any(ip in n for n in CLOUDFLARE)
    if not DOMAIN.fullmatch(value) or value in exact:
        return False
    return not any(value == s or value.endswith("." + s) for s in suffix)


def main(kind, path):
    lists = load_allowlist() if kind == "domain" else ()
    with open(path, encoding="utf-8", errors="replace") as f:
        values = {line.strip().lower().rstrip(".") for line in f if line.strip()}
    kept = sorted(v for v in values if usable(kind, v, *lists))
    with open(path, "w") as f:
        f.writelines(v + "\n" for v in kept)
    print(f"{kind}: kept {len(kept)}, dropped {len(values) - len(kept)}")
    for v in sorted(values - set(kept))[:50]:
        print(f"  dropped: {v[:120]!r}")
    if not kept:
        print(f"::warning::No usable {kind} IOCs were fetched - check the abuse.ch feeds")


if __name__ == "__main__":
    main(*sys.argv[1:])
