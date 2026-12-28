"""Select release tags from merged PRs on main's first-parent history.

Adapted from XS-MLVP/UCAgent (.github/scripts/version_policy.py).
Bootstrap tag is v0.1.0 (created with label `release:minor` or `release:major`).
"""

import argparse
import json
from pathlib import Path
import re
import subprocess


VERSION_TAG = re.compile(r"v([0-9]+)\.([0-9]+)\.([0-9]+)")
INITIAL_TAG = "v0.1.0"
RELEASE_LABELS = {"release:major": 0, "release:minor": 1, "release:patch": 2}
BOOTSTRAP_LABELS = {"release:minor", "release:major"}


def git(*args):
    """Read Git metadata without changing the checkout or refs."""
    return subprocess.check_output(["git", *args], text=True).strip()


def release_label(pull_request):
    """Require one release label and ignore labels unrelated to versioning."""
    labels = {label["name"] for label in pull_request["labels"]}
    selected = labels & RELEASE_LABELS.keys()
    if len(selected) != 1:
        raise ValueError(f"Expected exactly one of {', '.join(sorted(RELEASE_LABELS))}; found {sorted(selected)}")
    return selected.pop()


def tag_version(tag):
    """Parse canonical vX.Y.Z components."""
    match = VERSION_TAG.fullmatch(tag)
    if not match:
        raise ValueError(f"Expected a version tag vX.Y.Z, got {tag!r}")
    return tuple(map(int, match.groups()))


def release_history(base):
    """Index first-parent commits and version tags for the selected base."""
    tip = git("rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}")
    history = git("rev-list", "--first-parent", "--reverse", tip).splitlines()
    positions = {commit: index for index, commit in enumerate(history)}
    tags = {
        tag: (tag_version(tag), git("rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}"))
        for tag in git("tag", "--list", "v*").splitlines()
        if VERSION_TAG.fullmatch(tag)
    }
    return positions, tags


def next_tag(base, commit, pull_requests, require_pr):
    """Return a new or previously assigned tag; direct pushes do not get one."""
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Select a full commit SHA")
    merged = [
        pr for pr in pull_requests
        if pr.get("merged_at") and pr["base"]["ref"] == "main" and pr.get("merge_commit_sha") == commit
    ]
    if not merged and not require_pr:
        return None
    if len(merged) != 1:
        raise ValueError(f"Expected one merged main PR for {commit}; found {len(merged)}")

    positions, tags = release_history(base)
    if commit not in positions:
        raise ValueError(f"{commit} is outside {base}'s first-parent history")
    initial = tags.get(INITIAL_TAG)
    semver_start = positions.get(initial[1]) if initial and initial[1] in positions else None
    releases = {
        tag: (version, target)
        for tag, (version, target) in tags.items()
        if semver_start is not None and target in positions and positions[target] >= semver_start
    }
    existing = [tag for tag, (_, target) in releases.items() if target == commit]
    if len(existing) > 1:
        raise ValueError(f"Multiple semantic version tags already point at {commit}: {existing}")
    if existing:
        return existing[0]

    label = release_label(merged[0])
    if semver_start is None:
        if label not in BOOTSTRAP_LABELS:
            raise ValueError(f"The first SemVer release must use one of {sorted(BOOTSTRAP_LABELS)} and create {INITIAL_TAG}")
        if any(version == tag_version(INITIAL_TAG) for version, _ in tags.values()):
            raise ValueError(f"{INITIAL_TAG} already exists outside {base}'s first-parent history")
        return INITIAL_TAG

    previous = max(releases, key=lambda tag: positions[releases[tag][1]], default=None)
    if previous is None:
        raise ValueError(f"The initial SemVer tag {INITIAL_TAG} is not on {base}'s first-parent history")
    version, previous_commit = releases[previous]
    if positions[previous_commit] >= positions[commit]:
        raise ValueError(f"Cannot tag {commit} before the current release {previous}")

    component = RELEASE_LABELS[label]
    parts = list(version)
    parts[component] += 1
    parts[component + 1:] = [0] * (2 - component)
    following = tuple(parts)
    tag = "v" + ".".join(map(str, following))
    if any(number == following for number, _ in tags.values()):
        raise ValueError(f"Version {tag} already exists under another tag")
    return tag


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="origin/main", help="Reference for main's first-parent history")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("label", help="Check the release labels in a pull_request event")
    check.add_argument("event", type=Path)
    check.add_argument("--release-base", default="origin/main")
    check.add_argument("--require-bootstrap", action="store_true")
    plan = commands.add_parser("next", help="Plan the tag for a merged commit")
    plan.add_argument("commit")
    plan.add_argument("pull_requests", type=Path)
    plan.add_argument("--require-pr", action="store_true")
    resolve = commands.add_parser("resolve", help="Resolve an existing release tag on main")
    resolve.add_argument("--require-semver", action="store_true")
    resolve.add_argument("tag")
    args = parser.parse_args()
    try:
        if args.command == "label":
            selected = release_label(json.loads(args.event.read_text(encoding="utf-8"))["pull_request"])
            if args.require_bootstrap:
                positions, tags = release_history(args.release_base)
                initial = tags.get(INITIAL_TAG)
                if (not initial or initial[1] not in positions) and selected not in BOOTSTRAP_LABELS:
                    raise ValueError(f"The first SemVer release must use one of {sorted(BOOTSTRAP_LABELS)} and create {INITIAL_TAG}")
            print(selected)
        elif args.command == "next":
            tag = next_tag(args.base, args.commit, json.loads(args.pull_requests.read_text(encoding="utf-8")), args.require_pr)
            if tag:
                print(tag)
        else:
            positions, tags = release_history(args.base)
            history_tags = {tag: (version, sha) for tag, (version, sha) in tags.items() if sha in positions}
            if args.tag not in history_tags:
                raise ValueError(f"No version tag {args.tag!r} on {args.base}'s first-parent history")
            version, commit = history_tags[args.tag]
            canonical = "v" + ".".join(map(str, version))
            initial = history_tags.get(INITIAL_TAG)
            semver_start = positions[initial[1]] if initial else None
            if args.require_semver and (
                semver_start is None or positions[commit] < semver_start or args.tag != canonical
            ):
                raise ValueError(f"Expected a canonical SemVer release tag starting with {INITIAL_TAG}; got {args.tag!r}")
            print(commit)
    except (KeyError, OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Version policy: {error}\n")


if __name__ == "__main__":
    main()
