#!/usr/bin/env python3
"""Repoint the stable updater and adapt the official update manifest."""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

ABIS = ("arm64-v8a", "armeabi-v7a", "x86", "universal")
MANIFEST = "smarttube_stable2.json"


def configure(source, repo):
    url_file = source / "common/src/ststable/res/values/update_urls.xml"
    url_file.write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<resources>\n'
        '    <string-array name="update_urls">\n'
        f'        <item>https://github.com/{repo}/releases/latest/download/{MANIFEST}</item>\n'
        '    </string-array>\n'
        '</resources>\n'
    )
    gradle = source / "smarttubetv/build.gradle"
    content = gradle.read_text()
    updated, count = re.subn(r'(?m)^(\s*versionName\s+")([^"\n]+)(")', r'\1\2-personal\3', content, count=1)
    if count != 1:
        raise ValueError("Could not identify the app versionName")
    gradle.write_text(updated)


def collect_versions(value):
    if isinstance(value, dict):
        if "versionCode" in value:
            yield int(value["versionCode"])
        for child in value.values():
            yield from collect_versions(child)
    elif isinstance(value, list):
        for child in value:
            yield from collect_versions(child)


def adapt_manifest(value, downloads, seen_abis):
    if isinstance(value, dict):
        return {key: adapt_manifest(child, downloads, seen_abis) for key, child in value.items()}
    if isinstance(value, list):
        return [adapt_manifest(child, downloads, seen_abis) for child in value]
    if isinstance(value, str) and value.startswith(("https://", "http://")):
        path = urlsplit(value).path
        if path.lower().endswith(".apk"):
            abi = next((abi for abi in ABIS if path.endswith(f"_{abi}.apk")), "universal")
            seen_abis.add(abi)
            return downloads[abi]
    return value


def manifest(source, repo, tag, template, assets):
    code = int(re.search(r"(?m)^\s*versionCode\s+(\d+)", (source / "smarttubetv/build.gradle").read_text())[1])
    upstream = json.loads(template.read_text())
    if max(collect_versions(upstream), default=-1) != code:
        raise ValueError(f"Official manifest does not match source versionCode {code}; retry when upstream finishes publishing")
    downloads = {}
    for abi in ABIS:
        matches = list(assets.glob(f"*_{abi}.apk"))
        if len(matches) != 1:
            raise ValueError(f"Expected exactly one APK for {abi}, found {len(matches)}")
        downloads[abi] = f"https://github.com/{repo}/releases/download/{tag}/{matches[0].name}"
    seen_abis = set()
    adapted = adapt_manifest(upstream, downloads, seen_abis)
    if not seen_abis:
        raise ValueError("No APK URLs found in official manifest")
    (assets / MANIFEST).write_text(json.dumps(adapted, ensure_ascii=False, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("configure", "manifest"):
        subparser = commands.add_parser(command)
        subparser.add_argument("--source", type=Path, required=True)
        subparser.add_argument("--repo", required=True)
        if command == "manifest":
            subparser.add_argument("--tag", required=True)
            subparser.add_argument("--template", type=Path, required=True)
            subparser.add_argument("--assets", type=Path, required=True)
            subparser.set_defaults(function=manifest)
        else:
            subparser.set_defaults(function=configure)
    args = vars(parser.parse_args())
    function = args.pop("function")
    args.pop("command")
    function(**args)


if __name__ == "__main__":
    main()
