"""Fetch recent IOCs from the abuse.ch APIs into a text file. Needs ABUSECH_AUTH_KEY."""
import json
import os
import re
import sys
import urllib.parse
import urllib.request


def call(url, body=None, content_type=None):
    headers = {"Auth-Key": os.environ["ABUSECH_AUTH_KEY"], "User-Agent": "ioc-list-updater"}
    if content_type:
        headers["Content-Type"] = content_type
    with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=headers), timeout=60) as r:
        return json.load(r)


def urlhaus():
    data = call("https://urlhaus-api.abuse.ch/v1/urls/recent/")
    # The feed has always contributed hosts, not full URLs
    return [urllib.parse.urlsplit(u["url"]).hostname for u in data["urls"]]


def malwarebazaar():
    body = urllib.parse.urlencode({"query": "get_recent", "selector": "100"}).encode()
    data = call("https://mb-api.abuse.ch/api/v1/", body, "application/x-www-form-urlencoded")
    return [s.get(k) for s in data["data"] for k in ("sha256_hash", "sha1_hash", "md5_hash")]


def threatfox():
    body = json.dumps({"query": "get_iocs", "days": 2}).encode()
    data = call("https://threatfox-api.abuse.ch/api/v1/", body, "application/json")
    wanted = {"domain", "ip:port", "md5_hash", "sha1_hash", "sha256_hash"}
    return [i["ioc"] for i in data["data"] if i["ioc_type"] in wanted]


def main(path):
    if not os.environ.get("ABUSECH_AUTH_KEY"):
        sys.exit("::error::ABUSECH_AUTH_KEY secret is missing - no IOCs were fetched")
    values, failed = [], []
    for feed in (urlhaus, malwarebazaar, threatfox):
        try:
            got = [v for v in feed() if v and not re.search(r"\s", v)]
            if not got:
                raise ValueError("empty response")
            print(f"{feed.__name__}: {len(got)} values")
            values += got
        except Exception as e:
            failed.append(feed.__name__)
            print(f"::error::{feed.__name__} failed: {type(e).__name__}: {str(e)[:200]}")
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(v + "\n" for v in values)
    if failed:
        with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a") as f:
            f.write("failed=" + ",".join(failed) + "\n")


if __name__ == "__main__":
    main(sys.argv[1])
