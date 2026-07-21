<div align="center">

# 🐱‍👤 JSNinja

**One command. Two engines. One clean JSON file.**

JSNinja fuses [`jsluice`](https://github.com/BishopFox/jsluice) and [`xnLinkFinder`](https://github.com/xnl-h4ck3r/xnLinkFinder) into a single automated recon pipeline — no more juggling output formats, no more copy-pasting between terminals.

[![Python](https://img.shields.io/badge/Python-3.8%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-blue?style=flat-square)](#license)
[![Status](https://img.shields.io/badge/Status-Active-brightgreen?style=flat-square)](#)

</div>

---

## Why this exists

If you've done any real JS recon, you know the drill. You run `jsluice`, you get one flavor of output. You run `xnLinkFinder`, you get three different files in three different formats. Then you sit there trying to stitch endpoints, parameters, and wordlists together by hand before you can even start hunting.

JSNinja kills that friction. It runs both tools for you, understands each one's quirks, and hands you back a single tidy `jsninja.json` — every endpoint, every parameter, every wordlist entry, deduplicated and labeled by source. Point it at a target and go make coffee.

## What it actually does

1. **Runs `jsluice`** against your input to mine JS files for URLs, endpoints, and the exact line of code they came from.
2. **Runs `xnLinkFinder`** against the same input to crawl for additional endpoints, harvest parameters, and build a target-specific wordlist.
3. **Parses everything** — JSONL from jsluice, bracket-annotated plaintext from xnLinkFinder, plus its parameter and wordlist files.
4. **Merges & deduplicates** all of it into one clean, structured JSON file.
5. **Cleans up after itself**, wiping the intermediate temp files so your working directory stays tidy.

No manual merging. No mismatched formats. Just one output file you can feed straight into the next stage of your workflow.

## Features

- 🔗 **Unified output** — every endpoint tagged with its source (`jsluice` or `xnLinkFinder`), method, origin file, and source code where available
- 🧹 **Automatic deduplication** across endpoints, parameters, and wordlist entries
- 🛡️ **Graceful failure handling** — missing or empty tool output never crashes the run
- ⚡ **Pass-through arguments** — anything extra you type gets forwarded straight to `xnLinkFinder`
- 🧽 **Self-cleaning** — temporary `.txt` / `.json` artifacts are removed once the final file is written

## Requirements

Before running JSNinja, make sure both underlying tools are installed and available on your `PATH`:

| Tool | Purpose | Install |
|---|---|---|
| [`jsluice`](https://github.com/BishopFox/jsluice) | Extracts URLs/endpoints straight out of JS source | `go install github.com/BishopFox/jsluice/cmd/jsluice@latest` |
| [`xnLinkFinder`](https://github.com/xnl-h4ck3r/xnLinkFinder) | Crawls for endpoints, parameters, and target wordlists | `pip3 install xnLinkFinder` (or clone + `pip3 install -r requirements.txt`) |

You'll also need **Python 3.8+**. No third-party Python packages are required — JSNinja only uses the standard library.

## Installation

```bash
git clone https://github.com/micho0x/JSNinja.git
cd JSNinja
chmod +x jsninja.py
```

That's it. No `pip install`, no build step.

## Usage

```bash
python3 jsninja.py -i <input_file> -t <target_scope> [extra xnLinkFinder args...]
```

| Flag | Required | Description |
|---|---|---|
| `-i` | ✅ | Input file — URLs or JS file paths, one per line |
| `-t` | ✅ | Target scope — a domain, or a file listing domains |
| anything else | ❌ | Forwarded as-is to `xnLinkFinder` |

### Example

```bash
python3 jsninja.py -i urls.txt -t target.com
```

Need to pass something extra to `xnLinkFinder`, like a custom scope file or a different depth? Just tack it on — JSNinja will forward it automatically:

```bash
python3 jsninja.py -i urls.txt -t target.com -e js,json,php
```

When it finishes, you'll find everything neatly packed into `jsninja.json`:

```json
{
  "endpoints": [
    {
      "url": "/api/v1/users",
      "method": "POST",
      "source_code": "n.open(\"POST\",\"/_api/v1/users\")",
      "found_in": "https://target.com/app.js",
      "discovered_by": "jsluice"
    },
    {
      "url": "/features/browser-extension/",
      "method": null,
      "source_code": null,
      "found_in": "https://www.target.com/main.js",
      "discovered_by": "xnLinkFinder"
    }
  ],
  "parameters": ["user_id", "sort", "token"],
  "wordlist": ["dashboard", "api", "auth"]
}
```

### Optional flags

| Flag | Description |
|---|---|
| `--no-cleanup` | Keep the intermediate temp files instead of deleting them |
| `--skip-jsluice` | Skip re-running jsluice (reuse an existing `jsluice_out.json`) |
| `--skip-xnlinkfinder` | Skip re-running xnLinkFinder (reuse existing output files) |

## Querying `jsninja.json` with `jq`

Once you've got your merged file, [`jq`](https://jqlang.github.io/jq/) is the fastest way to slice and dice it. Here are the recipes you'll reach for most:

**List every discovered endpoint**

```bash
jq -r '.endpoints[].url' jsninja.json
```

**Filter endpoints by HTTP method** — handy for quickly spotting `POST` requests (the usual suspects for account takeover, IDOR, and injection testing):

```bash
jq -r '.endpoints[] | select(.method == "POST") | .url' jsninja.json
```

> Swap `"POST"` for `"GET"`, `"PUT"`, `"DELETE"`, or any other method you want to isolate.

**Filter endpoints by which tool found them** — useful if you want to sanity-check jsluice's parsing separately from xnLinkFinder's crawl:

```bash
jq -r '.endpoints[] | select(.discovered_by == "jsluice") | .url' jsninja.json
```

> Swap `"jsluice"` for `"xnLinkFinder"` to flip it the other way.

**Pair each endpoint with where it was found** — great for tracing a suspicious endpoint back to the exact JS file it came from:

```bash
jq -r '.endpoints[] | "\(.url)  -->  \(.found_in)"' jsninja.json
```

**Export parameters to their own file** — ready to feed into a fuzzer like `ffuf` or `Arjun`:

```bash
jq -r '.parameters[]' jsninja.json > params.txt
```

**Export the wordlist to its own file** — ready for directory/content discovery with `ffuf`, `feroxbuster`, or `gobuster`:

```bash
jq -r '.wordlist[]' jsninja.json > words.txt
```

These are just starting points — `jq` supports full filtering, sorting, and chaining, so mix and match the fields above (`url`, `method`, `discovered_by`, `found_in`, `source_code`) to build whatever slice of the data you need.

## How the pieces fit together

```
              ┌────────────┐
   input.txt ─┤  jsluice   ├─▶ jsluice_out.json (JSONL)
              └────────────┘
                                            \
              ┌────────────┐                 ▶  jsninja.py  ▶  jsninja.json
   input.txt ─┤ xnLinkFinder├─▶ output.txt,          /
              │            │   parameters.txt,
              └────────────┘   wordlist.txt
```

JSNinja doesn't reinvent either tool — it just orchestrates them and speaks both of their languages fluently, so you don't have to.

## Credits

JSNinja is purely a wrapper. All the actual heavy lifting — the JS parsing, the crawling, the pattern matching — is done by these two excellent tools and their creators:

- **[jsluice](https://github.com/BishopFox/jsluice)** — created by **Tom Hudson ([@tomnomnom](https://github.com/tomnomnom))** at **[Bishop Fox](https://bishopfox.com/)**. A Go-powered engine that uses real parsing (via `go-tree-sitter`) instead of fragile regex to pull URLs, secrets, and other gold out of JavaScript.
- **[xnLinkFinder](https://github.com/xnl-h4ck3r/xnLinkFinder)** — created by **[@xnl-h4ck3r](https://github.com/xnl-h4ck3r)**. A Python recon powerhouse for discovering endpoints, parameters, and building target-specific wordlists.

Massive respect to both authors — go star their repos, they've earned it.

## License

JSNinja itself is released under the MIT License. `jsluice` and `xnLinkFinder` are separate projects with their own licenses — check their repositories for details.

## Disclaimer

JSNinja is built for authorized security testing and bug bounty work only. Only ever point it at targets you own or have explicit permission to test. You are responsible for how you use it.

---

<div align="center">

Built for hunters, by hunters. 🕵️‍♂️

</div>
