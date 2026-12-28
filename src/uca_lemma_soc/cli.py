"""Command-line interface for querying uca-lemma-soc skills and constraint lemma packs."""

from __future__ import annotations

import argparse
import json
import sys

from . import find_lemma, list_packs, list_skills, load_pack, query_skill, skill_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="uca-lemma-soc", description="Query uca-lemma-soc skills and lemma packs.")
    sub = parser.add_subparsers(dest="command", required=True)

    sk = sub.add_parser("skill", help="Inspect or read bundled SKILL.md documents")
    sk.add_argument("--list", action="store_true", help="List bundled skill names")
    sk.add_argument("--name", default=None, help="Skill name (defaults to uca-lemma-soc)")
    sk.add_argument("--section", default=None, help="Optional Markdown heading or 1-based section ID")
    sk.add_argument("--path", action="store_true", help="Print the SKILL.md filesystem path")
    sk.add_argument("--json", action="store_true", help="Emit JSON output")

    pk = sub.add_parser("packs", help="List bundled lemma packs and counts")
    pk.add_argument("--layer", default=None, help="Comma-separated best_layer filter (e.g. ut,formal)")
    pk.add_argument("--json", action="store_true", help="Emit JSON output")

    sh = sub.add_parser("show", help="Show one lemma card by ID")
    sh.add_argument("lemma_id", help="Exact lemma ID (e.g. L-CACHE-INVALID-FIRST-01)")
    sh.add_argument("--json", action="store_true", help="Emit JSON output")

    args = parser.parse_args(argv)
    try:
        if args.command == "skill":
            if args.list:
                names = list_skills()
                print(json.dumps(names, ensure_ascii=False) if args.json else "\n".join(names))
                return 0
            if args.path:
                p = skill_path(args.name)
                print(json.dumps({"skill": p.parent.name, "path": str(p)}, ensure_ascii=False) if args.json else str(p))
                return 0
            res = query_skill(args.name, section=args.section)
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            elif res["ok"]:
                print(res["content"], end="" if res["content"].endswith("\n") else "\n")
            else:
                print(res["error"], file=sys.stderr)
            return 0 if res["ok"] else 1

        if args.command == "packs":
            allowed = {x.strip() for x in args.layer.split(",") if x.strip()} if args.layer else None
            rows = []
            for pid in list_packs():
                data = load_pack(pid)
                cards = data["lemmas"]
                shown = [c for c in cards if allowed is None or c.get("best_layer") in allowed]
                rows.append({
                    "pack_id": pid,
                    "version": data["manifest"]["version"],
                    "kind": data["manifest"]["kind"],
                    "count": len(shown),
                    "total": len(cards),
                })
            if args.json:
                print(json.dumps(rows, ensure_ascii=False, indent=2))
            else:
                for row in rows:
                    print(f"{row['pack_id']:14s} v{row['version']}  {row['kind']:8s}  {row['count']:2d}/{row['total']:2d}")
            return 0

        card = find_lemma(args.lemma_id)
        if args.json:
            print(json.dumps(card, ensure_ascii=False, indent=2))
        else:
            print(f"{card['id']} ({card['pack']}@{card['version']}) [{card.get('best_layer', 'ut')}] — {card['title']}")
            print(f"\nStatement:\n{card['statement'].strip()}")
            print(f"\nTrigger recipe:\n{card['trigger_recipe'].strip()}")
            print(f"\nObservation points:\n{card['observation_points'].strip()}")
        return 0
    except KeyError as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
