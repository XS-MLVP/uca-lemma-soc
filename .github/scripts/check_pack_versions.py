"""Check (or sync) manifest.yaml and lemmas.yaml versions across all Tier-1 packs."""

import argparse
from pathlib import Path
import re
import sys

import yaml


SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
VERSION_LINE_RE = re.compile(r"^(version:\s*)['\"]?\d+\.\d+\.\d+['\"]?(\s*)$", re.M)
ROOT = Path(__file__).resolve().parents[2]
PACKAGES = ROOT / "src/uca_lemma_soc/packs"


def check_or_apply(target: str, *, apply: bool) -> list[str]:
    if not SEMVER_RE.fullmatch(target):
        raise SystemExit(f"Expected strict SemVer X.Y.Z, got {target!r}")
    mismatches: list[str] = []
    for path in sorted(PACKAGES.rglob("manifest.yaml")):
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        if str(raw.get("version")) != target:
            mismatches.append(f"{path.relative_to(ROOT)}: {raw.get('version')} != {target}")
            if apply:
                text = path.read_text(encoding="utf-8")
                new_text, count = VERSION_LINE_RE.subn(rf"\g<1>'{target}'\g<2>", text, count=1)
                if count != 1:
                    raise SystemExit(f"Could not cleanly update version line in {path}")
                path.write_text(new_text, encoding="utf-8")
    for path in sorted(PACKAGES.rglob("lemmas.yaml")):
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        bad = [c.get("id") for c in raw.get("lemmas", []) if str(c.get("version")) != target]
        if bad:
            mismatches.append(f"{path.relative_to(ROOT)}: {len(bad)} cards != {target} (e.g. {bad[0]})")
            if apply:
                text = path.read_text(encoding="utf-8")
                new_text = re.sub(
                    r"^(\s+version:\s*)['\"]?\d+\.\d+\.\d+['\"]?(\s*)$",
                    rf"\g<1>'{target}'\g<2>",
                    text,
                    flags=re.M,
                )
                path.write_text(new_text, encoding="utf-8")
    return mismatches


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", help="Expected SemVer X.Y.Z (leading 'v' is stripped)")
    parser.add_argument("--apply", action="store_true", help="Rewrite mismatched manifest/card versions in place")
    args = parser.parse_args()
    target = args.version.removeprefix("v")
    mismatches = check_or_apply(target, apply=args.apply)
    if args.apply:
        remaining = check_or_apply(target, apply=False)
        if remaining:
            print("Remaining mismatches:\n" + "\n".join(remaining), file=sys.stderr)
            return 1
        print(f"Synced all pack manifests and lemma cards to {target} ({len(mismatches)} file(s) updated).")
        return 0
    if mismatches:
        print("Version mismatches:\n" + "\n".join(mismatches), file=sys.stderr)
        return 1
    print(f"All pack manifests and lemma cards match {target}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
