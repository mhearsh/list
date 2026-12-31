# IOC Repository

## Language
**Always respond in Hebrew (עברית) only.**

## Files
| File | Content |
|------|---------|
| `Bad_IP_Address.txt` | Malicious IPs |
| `FQDN_list.txt` | Malicious domains |
| `SHA256_list.txt` | SHA256 hashes |
| `MD5_list.txt` | MD5 hashes |
| `SHA1_list.txt` | SHA1 hashes |

## Git Workflow
- Push to `claude/**` branches → **auto-merged to main** via GitHub Actions
- **After every push, verify merge:**
  ```bash
  sleep 5 && git fetch origin main && git log origin/main --oneline -5
  git show origin/main:<file> | grep "<IOC>"  # Confirm IOC in main
  ```

## Adding IOCs - always use the script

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

### Summary Table (Required)
After adding IOCs, display Hebrew summary:

| סוג IOC | קובץ | כמות |
|---------|------|------|
| IP Addresses | Bad_IP_Address.txt | X |
| Domains | FQDN_list.txt | X |
| SHA256 | SHA256_list.txt | X |
| MD5 | MD5_list.txt | X |
| SHA1 | SHA1_list.txt | X |
| **סה"כ** | | **X** |

Include: source, date, threat level, TLP when available.

## Skills
- `/add-iocs` - Add IOCs from text or MISP CSV

## Commands
```bash
git push -u origin claude/<branch>     # Push (triggers auto-merge)
gh workflow run auto-fetch-iocs.yml    # Manual IOC fetch
```
