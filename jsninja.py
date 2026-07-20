#!/usr/bin/env python3
"""
JSNinja - A wrapper tool that automates jsluice + xnLinkFinder execution,
parses their outputs, and merges everything into a single unified
jsninja.json file.

Usage:
    python3 jsninja.py -i <input_file> -t <target_scope> [other xnLinkFinder args...]
"""

import argparse
import json
import os
import subprocess
import sys
from typing import List, Dict, Any, Optional


# ---------------------------------------------------------------------------
# File names used for intermediate / temporary artifacts
# ---------------------------------------------------------------------------
JSLUICE_OUT = "jsluice_out.json"
XNLF_OUTPUT = "output.txt"
XNLF_PARAMETERS = "parameters.txt"
XNLF_WORDLIST = "wordlist.txt"
FINAL_OUTPUT = "jsninja.json"

TEMP_FILES = [JSLUICE_OUT, XNLF_OUTPUT, XNLF_PARAMETERS, XNLF_WORDLIST]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def log(msg: str, level: str = "INFO") -> None:
    prefix = {
        "INFO": "[*]",
        "OK": "[+]",
        "WARN": "[!]",
        "ERR": "[-]",
    }.get(level, "[*]")
    print(f"{prefix} {msg}")


def run_command(cmd: str) -> bool:
    """Run a shell command, streaming output. Returns True on success."""
    log(f"Running: {cmd}")
    try:
        result = subprocess.run(cmd, shell=True, check=False)
        if result.returncode != 0:
            log(f"Command exited with non-zero status ({result.returncode}): {cmd}", "WARN")
            return False
        return True
    except FileNotFoundError as e:
        log(f"Command not found: {e}", "ERR")
        return False
    except Exception as e:
        log(f"Unexpected error running command: {e}", "ERR")
        return False


def read_lines_safe(path: str) -> List[str]:
    """Read non-empty, stripped lines from a file. Returns [] if missing."""
    if not os.path.isfile(path):
        log(f"File not found, skipping: {path}", "WARN")
        return []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return [line.strip() for line in f if line.strip()]
    except Exception as e:
        log(f"Error reading {path}: {e}", "ERR")
        return []


# ---------------------------------------------------------------------------
# Execution of underlying tools
# ---------------------------------------------------------------------------
def run_jsluice(input_file: str) -> None:
    log("Executing jsluice...")
    cmd = f"cat {shq(input_file)} | jsluice urls -I -S -R -u > {JSLUICE_OUT}"
    run_command(cmd)


def run_xnlinkfinder(input_file: str, target_scope: str, extra_args: List[str]) -> None:
    log("Executing xnLinkFinder...")
    extra = " ".join(shq(a) for a in extra_args) if extra_args else ""
    cmd = (
        f"xnLinkFinder -i {shq(input_file)} -owl {XNLF_WORDLIST} -xrel -d 2 "
        f"-insecure -s429 -s403 -orig -sf {shq(target_scope)}"
    )
    if extra:
        cmd += f" {extra}"
    run_command(cmd)


def shq(value: str) -> str:
    """Minimal shell-quoting helper for building command strings."""
    import shlex
    return shlex.quote(value)


# ---------------------------------------------------------------------------
# Parsers
# ---------------------------------------------------------------------------
def parse_jsluice(path: str = JSLUICE_OUT) -> List[Dict[str, Any]]:
    """Parse JSONL output from jsluice into unified endpoint dicts."""
    endpoints = []
    if not os.path.isfile(path):
        log(f"File not found, skipping: {path}", "WARN")
        return endpoints

    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for lineno, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                log(f"Skipping malformed JSON at {path}:{lineno}", "WARN")
                continue

            url = obj.get("url")
            if not url:
                continue

            endpoints.append({
                "url": url,
                "method": obj.get("method") or None,
                "source_code": obj.get("source") or None,
                "found_in": obj.get("filename") or None,
                "discovered_by": "jsluice",
            })
    return endpoints


def parse_xnlinkfinder_output(path: str = XNLF_OUTPUT) -> List[Dict[str, Any]]:
    """
    Parse xnLinkFinder's -orig formatted output.txt.
    Expected line format:
        <endpoint>  [<origin_url>]
    """
    endpoints = []
    lines = read_lines_safe(path)

    for line in lines:
        origin = None
        endpoint = line

        # Extract the last bracketed segment as the origin, if present.
        if "[" in line and line.rstrip().endswith("]"):
            idx = line.rfind("[")
            endpoint = line[:idx].strip()
            origin = line[idx + 1:].rstrip().rstrip("]").strip()

        if not endpoint:
            continue

        endpoints.append({
            "url": endpoint,
            "method": None,
            "source_code": None,
            "found_in": origin,
            "discovered_by": "xnLinkFinder",
        })
    return endpoints


def parse_simple_list(path: str) -> List[str]:
    """Parse a plain-text file with one entry per line (parameters/wordlist)."""
    return read_lines_safe(path)


# ---------------------------------------------------------------------------
# Deduplication
# ---------------------------------------------------------------------------
def dedupe_endpoints(endpoints: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Remove exact-duplicate endpoint entries, preserving first-seen order."""
    seen = set()
    unique = []
    for ep in endpoints:
        key = json.dumps(ep, sort_keys=True)
        if key not in seen:
            seen.add(key)
            unique.append(ep)
    return unique


def dedupe_strings(items: List[str]) -> List[str]:
    seen = set()
    unique = []
    for item in items:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique


# ---------------------------------------------------------------------------
# Cleanup
# ---------------------------------------------------------------------------
def cleanup_temp_files() -> None:
    for fname in TEMP_FILES:
        if os.path.isfile(fname):
            try:
                os.remove(fname)
                log(f"Removed temporary file: {fname}")
            except Exception as e:
                log(f"Could not remove {fname}: {e}", "WARN")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jsninja.py",
        description="JSNinja - merges jsluice + xnLinkFinder recon output into one JSON file.",
        epilog="Any additional arguments not recognized above are forwarded verbatim to xnLinkFinder.",
    )
    parser.add_argument("-i", dest="input_file", required=True,
                         help="Input file containing URLs or JS file paths.")
    parser.add_argument("-t", dest="target_scope", required=True,
                         help="Target scope: a domain or a file containing domains (passed as -sf to xnLinkFinder).")
    parser.add_argument("--no-cleanup", action="store_true",
                         help="Keep intermediate temp files instead of deleting them.")
    parser.add_argument("--skip-jsluice", action="store_true",
                         help="Skip running jsluice (useful if jsluice_out.json already exists).")
    parser.add_argument("--skip-xnlinkfinder", action="store_true",
                         help="Skip running xnLinkFinder (useful if its output files already exist).")
    return parser


def main() -> None:
    parser = build_arg_parser()
    # parse_known_args lets us dynamically capture any extra args and forward
    # them to xnLinkFinder, per the requirement.
    args, extra_args = parser.parse_known_args()

    if not os.path.isfile(args.input_file):
        log(f"Input file does not exist: {args.input_file}", "ERR")
        sys.exit(1)

    # --- Run underlying tools -------------------------------------------------
    if not args.skip_jsluice:
        run_jsluice(args.input_file)
    else:
        log("Skipping jsluice execution (--skip-jsluice).")

    if not args.skip_xnlinkfinder:
        run_xnlinkfinder(args.input_file, args.target_scope, extra_args)
    else:
        log("Skipping xnLinkFinder execution (--skip-xnlinkfinder).")

    # --- Parse outputs ---------------------------------------------------------
    log("Parsing jsluice output...")
    jsluice_endpoints = parse_jsluice(JSLUICE_OUT)
    log(f"  -> {len(jsluice_endpoints)} endpoints from jsluice")

    log("Parsing xnLinkFinder output...")
    xnlf_endpoints = parse_xnlinkfinder_output(XNLF_OUTPUT)
    log(f"  -> {len(xnlf_endpoints)} endpoints from xnLinkFinder")

    log("Parsing xnLinkFinder parameters...")
    parameters = parse_simple_list(XNLF_PARAMETERS)
    log(f"  -> {len(parameters)} parameters found")

    log("Parsing xnLinkFinder wordlist...")
    wordlist = parse_simple_list(XNLF_WORDLIST)
    log(f"  -> {len(wordlist)} wordlist entries found")

    # --- Merge & dedupe ---------------------------------------------------------
    all_endpoints = dedupe_endpoints(jsluice_endpoints + xnlf_endpoints)
    all_parameters = dedupe_strings(parameters)
    all_wordlist = dedupe_strings(wordlist)

    final_data = {
        "endpoints": all_endpoints,
        "parameters": all_parameters,
        "wordlist": all_wordlist,
    }

    # --- Write final output ------------------------------------------------------
    try:
        with open(FINAL_OUTPUT, "w", encoding="utf-8") as f:
            json.dump(final_data, f, indent=2, ensure_ascii=False)
        log(f"Wrote merged results to {FINAL_OUTPUT}", "OK")
        log(f"Summary: {len(all_endpoints)} endpoints, "
            f"{len(all_parameters)} parameters, {len(all_wordlist)} wordlist entries", "OK")
    except Exception as e:
        log(f"Failed to write {FINAL_OUTPUT}: {e}", "ERR")
        sys.exit(1)

    # --- Cleanup ------------------------------------------------------------------
    if not args.no_cleanup:
        cleanup_temp_files()
    else:
        log("Skipping cleanup (--no-cleanup set).")


if __name__ == "__main__":
    main()
