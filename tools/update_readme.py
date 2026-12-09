"""Point the download tables in README.md and README.en.md at a release.

usage: python tools/update_readme.py <tag, e.g. v0.6.2> <assets.json>
assets.json = the release's assets as given by the GitHub API: [{"name": ..., "size": ...}, ...]
Changes nothing unless all four installers are in the release.
"""
import json
import re
import sys

SUFFIXES = ["Windows-x64-Setup.exe", "MacOSX-arm64.pkg", "MacOSX-x86_64.pkg", "Linux-x86_64.sh"]
FILES = ["README.md", "README.en.md"]


def main(tag: str, assets_path: str) -> int:
    version = tag.lstrip("v")
    assets = {a["name"]: a["size"] for a in json.load(open(assets_path, encoding="utf-8"))}
    sizes = {}
    for suf in SUFFIXES:
        name = f"SmartPhylo-{version}-{suf}"
        if name not in assets:
            print(f"{name} not in the release yet — README left unchanged")
            return 0
        sizes[suf] = round(assets[name] / 1048576)
    changed = []
    for path in FILES:
        text = open(path, encoding="utf-8").read()
        new = re.sub(r"/releases/download/v[\d.]+/", f"/releases/download/{tag}/", text)
        for suf in SUFFIXES:
            new = re.sub(r"SmartPhylo-[\d.]+-" + re.escape(suf), f"SmartPhylo-{version}-{suf}", new)
            new = re.sub(r"(SmartPhylo-[\d.]+-" + re.escape(suf) + r"\)) \(\d+ MB\)", rf"\1 ({sizes[suf]} MB)", new)
        if new != text:
            open(path, "w", encoding="utf-8").write(new)
            changed.append(path)
    print("updated:", ", ".join(changed) if changed else "nothing (already up to date)")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
