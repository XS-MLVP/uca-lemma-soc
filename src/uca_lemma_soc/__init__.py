"""Expose clean-room Tier-1 SoC/CPU constraint lemma packs and bundled skills."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any


_PKG_ROOT = Path(__file__).resolve().parent
_PACKS_ROOT = _PKG_ROOT / "packs"
_SKILLS_ROOT = _PKG_ROOT / "skills"
PRIMARY_SKILL = "uca-lemma-soc"
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


def list_packs() -> list[str]:
    """Return all bundled pack IDs in sorted order."""
    return sorted(
        child.name for child in _PACKS_ROOT.iterdir()
        if child.is_dir() and (child / "manifest.yaml").is_file()
    )


def pack_dir(pack_id: str) -> Path:
    """Return the directory containing manifest.yaml and lemmas.yaml for one pack."""
    target = _PACKS_ROOT / pack_id
    if not (target / "manifest.yaml").is_file():
        raise KeyError(f"Unknown lemma pack id: {pack_id!r}")
    return target


def load_pack(pack_id: str) -> dict[str, Any]:
    """Load one pack's manifest and lemma cards (requires PyYAML)."""
    import yaml

    root = pack_dir(pack_id)
    manifest = yaml.safe_load((root / "manifest.yaml").read_text(encoding="utf-8"))
    lemmas = yaml.safe_load((root / manifest["lemmas_file"]).read_text(encoding="utf-8"))["lemmas"]
    return {"manifest": manifest, "lemmas": lemmas, "path": str(root)}


def find_lemma(lemma_id: str) -> dict[str, Any]:
    """Return one lemma card dict by exact ID across all bundled packs."""
    for pid in list_packs():
        data = load_pack(pid)
        for card in data["lemmas"]:
            if card.get("id") == lemma_id:
                return card
    raise KeyError(f"Unknown lemma id: {lemma_id!r}")


def skill_root() -> Path:
    """Return the package directory containing bundled SKILL.md collections."""
    return _SKILLS_ROOT


def list_skills() -> list[str]:
    """Return sorted names of all skills bundled in this package."""
    if not _SKILLS_ROOT.is_dir():
        return []
    return sorted(
        child.name for child in _SKILLS_ROOT.iterdir()
        if child.is_dir() and (child / "SKILL.md").is_file()
    )


def skill_path(name: str | None = None) -> Path:
    """Return the path to a bundled skill's SKILL.md (defaults to primary skill)."""
    target_name = (name or PRIMARY_SKILL).strip()
    if "/" in target_name or "\\" in target_name or target_name in ("", ".", ".."):
        raise KeyError(f"Invalid skill name: {name!r}")
    path = _SKILLS_ROOT / target_name / "SKILL.md"
    if not path.is_file():
        raise KeyError(f"Unknown skill {target_name!r}; available: {list_skills()}")
    return path


def _parse_markdown_sections(text: str) -> list[tuple[int, int, str]]:
    """Return (level, line_index, heading_title) entries outside fenced code blocks."""
    lines = text.splitlines()
    in_fence = False
    in_frontmatter = bool(lines and lines[0].strip() == "---")
    sections: list[tuple[int, int, str]] = []
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if in_frontmatter:
            if idx > 0 and stripped == "---":
                in_frontmatter = False
            continue
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = _HEADING_RE.match(line)
        if m:
            sections.append((len(m.group(1)), idx, m.group(2).strip()))
    return sections


def query_skill(name: str | None = None, *, section: str | None = None) -> dict[str, Any]:
    """Return structured skill content or a requested Markdown section."""
    path = skill_path(name)
    text = path.read_text(encoding="utf-8")
    headings = _parse_markdown_sections(text)
    sections_map = {str(i): title for i, (_, _, title) in enumerate(headings, 1)}
    base = {
        "ok": True,
        "package": "uca-lemma-soc",
        "skill": path.parent.name,
        "available_skills": list_skills(),
        "source": f"skills/{path.parent.name}/SKILL.md",
        "sections": sections_map,
    }
    if section is None:
        return {**base, "content": text}
    key = section.strip()
    matches = [int(key) - 1] if key in sections_map else [
        i for i, (_, _, title) in enumerate(headings) if title == key
    ]
    if len(matches) != 1:
        return {
            **base,
            "ok": False,
            "error": f"Unknown or ambiguous section {section!r}.",
            "next_action": "Choose a section ID or exact heading from 'sections'.",
        }
    idx = matches[0]
    level, start, title = headings[idx]
    lines = text.splitlines(keepends=True)
    end = next((line_no for depth, line_no, _ in headings[idx + 1:] if depth <= level), len(lines))
    return {**base, "section": title, "content": "".join(lines[start:end])}


def read_skill(name: str | None = None, *, section: str | None = None) -> str:
    """Return raw Markdown text for a bundled skill (or a single section)."""
    result = query_skill(name, section=section)
    if not result["ok"]:
        raise KeyError(result["error"])
    return str(result["content"])


def get_aia_pack() -> Path: return pack_dir("aia")
def get_axi4_pack() -> Path: return pack_dir("axi4")
def get_cache_pack() -> Path: return pack_dir("cache")
def get_chi_pack() -> Path: return pack_dir("chi")
def get_debug_pack() -> Path: return pack_dir("debug")
def get_fpu_pack() -> Path: return pack_dir("fpu")
def get_io_periph_pack() -> Path: return pack_dir("io-periph")
def get_ooo_pipe_pack() -> Path: return pack_dir("ooo-pipe")
def get_power_reset_pack() -> Path: return pack_dir("power-reset")
def get_ras_pack() -> Path: return pack_dir("ras")
def get_riscv_cbo_pack() -> Path: return pack_dir("riscv-cbo")
def get_riscv_csr_pack() -> Path: return pack_dir("riscv-csr")
def get_riscv_inst_pack() -> Path: return pack_dir("riscv-inst")
def get_riscv_iommu_pack() -> Path: return pack_dir("riscv-iommu")
def get_riscv_mem_pack() -> Path: return pack_dir("riscv-mem")
def get_riscv_mmu_pack() -> Path: return pack_dir("riscv-mmu")
def get_riscv_pmp_pack() -> Path: return pack_dir("riscv-pmp")
def get_riscv_vec_pack() -> Path: return pack_dir("riscv-vec")
def get_tilelink_pack() -> Path: return pack_dir("tilelink")
