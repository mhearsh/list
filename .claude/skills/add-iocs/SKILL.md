---
name: add-iocs
description: Add IOCs to the repository from text, MISP CSV, or other formats. Use when user shares IP addresses, domains, hashes, or MISP exports.
argument-hint: [paste IOCs or describe source]
---

# Add IOCs

Never edit the lists by hand. One script cleans, validates, removes duplicates and puts each value in the right file:

```bash
git fetch origin main && git merge origin/main --no-edit
python3 .github/scripts/iocs.py add <input-file> --source "Event 123: Name" --tlp clear --level High          # preview
python3 .github/scripts/iocs.py add <input-file> --source "Event 123: Name" --tlp clear --level High --write  # apply
```

- Save the user's text or CSV (MISP / CERT-IL) to the scratchpad and pass it as is. For several events, use one file and one run per event.
- Remove links to the report itself (Telegram, blogs) from free text; they are sources, not IOCs.
- Read the preview before `--write`: check that nothing legitimate is added and that rejected values make sense.
- **TLP:AMBER / RED: stop and ask.** This repository is public. Use `--allow-restricted` only after the user explicitly approves that event.
- **Never add, rename, move or delete list files.** Firewalls are linked to the five existing files by URL. A value that fits no category goes to `FQDN_list.txt` as is.
- Do not add address ranges (CIDR); list single addresses.
- Always tell the user what was added, what was a duplicate and what was rejected, with the reason.
- New legitimate or shared services go in `.github/allowlist-domains.txt`.

| Value | Where it goes |
|---|---|
| IP | `Bad_IP_Address.txt`: public single addresses, no port |
| Domain | `FQDN_list.txt`: lowercase, no protocol, path or port |
| URL | `FQDN_list.txt` as is; its host is also added unless it is a shared service |
| Hash | `MD5_list.txt` / `SHA1_list.txt` / `SHA256_list.txt`: lowercase |
| Email | `FQDN_list.txt` as is |

The merge to main runs `iocs.py tidy`, which removes duplicates and invalid values that slipped in.

## Publish

Commit the changed lists with a descriptive message, push to the `claude/**` branch, then confirm that `origin/main` contains the commit. If main moved, merge it and run the script again; do not resolve list conflicts by hand.

## Output Requirements

### Always respond in Hebrew (עברית)

### Summary Table (Required)
After adding IOCs, display:

```markdown
## סיכום הוספת IOCs

| סוג IOC | קובץ | כמות |
|---------|------|------|
| IP Addresses | Bad_IP_Address.txt | X |
| Domains | FQDN_list.txt | X |
| SHA256 | SHA256_list.txt | X |
| MD5 | MD5_list.txt | X |
| SHA1 | SHA1_list.txt | X |
| **סה"כ** | | **X** |

**מקור:** <source name>
**תאריך:** YYYY-MM-DD
**רמת איום:** High/Medium/Low
**TLP:** CLEAR/GREEN/AMBER/RED
```

### For MISP with Multiple Events
Create separate sections per event:

```markdown
### Event XXXXX: <event_info>
| סוג IOC | קובץ | כמות |
...
**מקור:** INCD | **TLP:** AMBER | **רמת איום:** High
```

Then show combined total.
