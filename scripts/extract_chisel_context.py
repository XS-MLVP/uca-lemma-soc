#!/usr/bin/env python3
"""Deterministic Chisel/Scala + SystemVerilog quasi-spec clue extractor (zero LLM tokens).

Produces a compact JSON clue artifact suitable for ``runtime_options.ut_analysis_sources``:
- Semantic single-line (``//``) and block (``/* ... */``) comments near assertions/state updates
- Assertions/assumptions/covers (Chisel ``XSError``/``assert``/``require``/``assume``/``cover``;
  SV ``assert``/``assume``/``cover``/``property``)
- General paired ``valid`` vs payload pipeline mismatches (``RegNext`` vs ``RegEnable`` or
  mismatched ``RegNext`` nesting depth), independent of line order, blank lines, or signal names
- General conditional-only register update candidates (``Reg``/``RegInit`` written only inside
  ``when``/``elsewhen``/``if`` without unconditional default, plus ``RegEnable`` declarations,
  and SV ``always_ff``/``always @`` conditional-only updates)
- General 1-hop neighbor cross-reference derived strictly from the DUT's declared class/module
  name and exported port/bundle names (zero hardcoded module- or bug-specific signal names)

All outputs are stamped ``trust: "quasi-spec-clue (NOT basis: confirmed)"``.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re


_CHISEL_ASSERT_RE = re.compile(r"\b(XSError|assert|require|assume|cover)\s*\(")
_SV_ASSERT_RE = re.compile(r"\b(assert|assume|cover)\s+(?:property\s*)?\(|\bassert\s*\(|\bproperty\s+([A-Za-z_]\w*)")
_REG_CALL_RE = re.compile(r"\b(RegEnable|RegNext)\s*\(")
_REG_DECL_RE = re.compile(r"^\s*val\s+([A-Za-z_]\w*)\s*=\s*(RegInit|RegEnable|RegNext|Reg)\s*[(\[]")
_CHISEL_ASSIGN_RE = re.compile(r"^\s*(?:val\s+)?([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)(?:\([^)]*\))?\s*(?::=|=)\s*(.+)$")
_CLASS_DECL_RE = re.compile(r"\b(?:abstract\s+)?class\s+([A-Z][A-Za-z0-9_]*)\b")
_SV_MODULE_RE = re.compile(r"\bmodule\s+([A-Za-z_]\w*)\b")
_SV_PORT_DECL_RE = re.compile(
    r"\b(?:input|output|inout)\b(?:\s+(?:wire|logic|reg|signed|unsigned))*\s*(?:\[[^\]]+\]\s*)*([A-Za-z_]\w*)"
)
_BLOCK_START_RE = re.compile(r"\b(when|elsewhen|otherwise|if|else)\b")
_ALWAYS_RE = re.compile(r"\balways(?:_ff)?\s*(?:@\s*\([^)]*\))?")
_SV_NBA_RE = re.compile(r"\b([A-Za-z_]\w*)(?:\[[^\]]+\])?\s*<=\s*")
_NEW_INST_RE_TMPL = r"\b(?:val\s+)?([A-Za-z_]\w*)\s*=\s*(?:Module\s*\(\s*)?new\s+{name}\b"

_COMMENT_KEYWORDS = (
    "todo", "fixme", "hack", "note", "warning", "bug", "safety", "invariant",
    "assume", "guarantee", "must", "never", "only", "cycle", "delay", "latency",
    "flush", "kill", "cancel", "reset", "stall", "backpressure", "overflow",
    "underflow", "stale", "hazard", "race", "atomic", "retry", "bypass",
    "forward", "onehot", "priority", "width", "trunc", "wrap", "saturat",
    "wait", "ignore", "occup",
)

_PAYLOAD_ROLES = (
    "bits", "data", "payload", "paddr", "vaddr", "addr", "meta", "tag",
    "info", "flag", "mask", "error", "err", "way", "idx", "id", "op", "cmd",
)
_ROLE_PATTERN = "|".join(("valid", *_PAYLOAD_ROLES))
_DOTTED_ROLE_RE = re.compile(rf"^([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\.({_ROLE_PATTERN})(?:\.[A-Za-z_]\w*)*$")
_SNAKE_ROLE_RE = re.compile(rf"^([A-Za-z_]\w*)_({_ROLE_PATTERN})$", re.IGNORECASE)
_CAMEL_ROLE_RE = re.compile(
    r"^([A-Za-z_][A-Za-z0-9_]*?)(" + "|".join(r.capitalize() for r in ("valid", *_PAYLOAD_ROLES)) + r")$"
)

_GENERIC_PORTS = {
    "clock", "reset", "clk", "rst", "rst_n", "aresetn", "valid", "ready",
    "bits", "data", "io", "en", "enable", "in", "out", "id", "addr", "req",
    "resp", "state", "flag", "mask", "err", "error", "cnt", "count",
}


def _strip_comments_and_strings(line: str) -> str:
    """Remove string literals and line comments so brace/token scanning ignores prose."""
    out = re.sub(r'"(?:\\.|[^"\\])*"', '""', line)
    if "//" in out:
        out = out.split("//", 1)[0]
    return out


def _collect_comments_by_line(lines: list[str]) -> tuple[dict[int, str], list[dict]]:
    """Collect ``//`` and ``/* ... */`` comments and flag verification-relevant remarks."""
    line_comments: dict[int, str] = {}
    semantic_comments: list[dict] = []
    in_block = False
    block_buf: list[str] = []
    block_start = 0

    for idx, raw in enumerate(lines, 1):
        text = raw
        if in_block:
            if "*/" in text:
                part, _rest = text.split("*/", 1)
                cleaned = part.strip().lstrip("*").strip()
                if cleaned:
                    block_buf.append(cleaned)
                joined = " ".join(block_buf).strip()
                if joined:
                    line_comments[idx] = joined[:240]
                    if any(k in joined.lower() for k in _COMMENT_KEYWORDS):
                        semantic_comments.append({"line": block_start, "text": joined[:240]})
                in_block = False
                block_buf = []
            else:
                cleaned = text.strip().lstrip("*").strip()
                if cleaned:
                    block_buf.append(cleaned)
            continue

        stripped = text.strip()
        if "/*" in stripped:
            before, after = stripped.split("/*", 1)
            if "*/" in after:
                inner, _rest = after.split("*/", 1)
                cleaned = inner.strip().lstrip("*").strip()
                if cleaned:
                    line_comments[idx] = cleaned[:240]
                    if any(k in cleaned.lower() for k in _COMMENT_KEYWORDS):
                        semantic_comments.append({"line": idx, "text": cleaned[:240]})
            elif not before.strip().startswith("//"):
                in_block = True
                block_start = idx
                cleaned = after.strip().lstrip("*").strip()
                block_buf = [cleaned] if cleaned else []
            continue

        if "//" in text and '"' not in text.split("//", 1)[0]:
            comment = text.split("//", 1)[1].strip()
            if comment and len(comment) >= 4:
                line_comments[idx] = comment[:240]
                if any(k in comment.lower() for k in _COMMENT_KEYWORDS):
                    semantic_comments.append({"line": idx, "text": comment[:240]})
    return line_comments, semantic_comments


def _nearby_comment(line_comments: dict[int, str], line_no: int) -> str:
    """Return up to 3 contiguous preceding comment lines (or inline comment) for a statement."""
    parts: list[str] = []
    cur = line_no - 1
    while cur >= 1 and len(parts) < 3:
        if cur in line_comments:
            parts.append(line_comments[cur])
            cur -= 1
        else:
            break
    parts.reverse()
    if line_no in line_comments:
        parts.append(line_comments[line_no])
    return " ".join(parts)[:240]


def _collect_statement(lines: list[str], start_idx: int, max_lines: int = 6) -> str:
    """Join continuation lines until parentheses balance (bounded by ``max_lines``)."""
    buf: list[str] = []
    balance = 0
    started = False
    for offset in range(max_lines):
        pos = start_idx - 1 + offset
        if pos >= len(lines):
            break
        code = _strip_comments_and_strings(lines[pos]).strip()
        if not code:
            if started:
                break
            continue
        buf.append(code)
        delta = code.count("(") - code.count(")")
        if "(" in code:
            started = True
        balance += delta
        if started and balance <= 0:
            break
        if not started and offset >= 0:
            break
    return " ".join(buf)


def _split_signal_role(lhs: str) -> tuple[str, str] | None:
    """Split a signal LHS into ``(base_key, role)`` using generic naming conventions."""
    match = _DOTTED_ROLE_RE.match(lhs)
    if match:
        return match.group(1), match.group(2).lower()
    match = _SNAKE_ROLE_RE.match(lhs)
    if match:
        return match.group(1), match.group(2).lower()
    match = _CAMEL_ROLE_RE.match(lhs)
    if match:
        return match.group(1), match.group(2).lower()
    return None


def _reg_nesting_depth(expr: str, kind: str) -> int:
    """Estimate pipeline depth for nested ``RegNext(RegNext(...))`` expressions."""
    if kind != "RegNext":
        return 1
    depth = 0
    idx = 0
    while True:
        found = expr.find("RegNext(", idx)
        if found == -1:
            break
        depth += 1
        idx = found + len("RegNext(")
    return max(depth, 1)


def _extract_chisel_dut_ports(lines: list[str], preferred_stem: str = "") -> tuple[str, list[str]]:
    """Extract primary module class name and top-level IO bundle port names from Chisel/Scala."""
    dut_name = ""
    fallback_name = ""
    in_io = False
    brace_depth = 0
    io_entry_depth = 0
    ports: list[str] = []

    for raw in lines:
        code = _strip_comments_and_strings(raw)
        m = _CLASS_DECL_RE.search(code)
        if m:
            cname = m.group(1)
            if not fallback_name:
                fallback_name = cname
            if preferred_stem and cname == preferred_stem:
                dut_name = cname
            elif not dut_name and re.search(r"\bextends\b.*\bModule\b", code):
                dut_name = cname
        if not in_io and re.search(r"\bval\s+io\s*=\s*IO\s*\(", code):
            in_io = True
            io_entry_depth = brace_depth
        if in_io:
            # Capture top-level fields directly inside the IO bundle.
            if brace_depth == io_entry_depth + 1:
                pm = re.match(r"^\s*val\s+([A-Za-z_]\w*)\s*=", code)
                if pm:
                    ports.append(pm.group(1))
            brace_depth += code.count("{") - code.count("}")
            if brace_depth <= io_entry_depth and "}" in code:
                in_io = False
        else:
            brace_depth += code.count("{") - code.count("}")
    return dut_name or fallback_name, sorted(set(ports))


def _extract_sv_header(sv_text: str) -> tuple[str, list[str]]:
    """Extract SV module name and all declared top-level port names."""
    mod_match = _SV_MODULE_RE.search(sv_text)
    module_name = mod_match.group(1) if mod_match else ""
    header = sv_text
    if mod_match:
        start = sv_text.find("(", mod_match.end())
        if start != -1:
            depth = 0
            end = start
            for i in range(start, min(len(sv_text), start + 65536)):
                if sv_text[i] == "(":
                    depth += 1
                elif sv_text[i] == ")":
                    depth -= 1
                    if depth == 0:
                        end = i + 1
                        break
            header = sv_text[start:end]
    ports = sorted(set(_SV_PORT_DECL_RE.findall(header)))
    return module_name, ports


def _neighbor_tokens_from_ports(ports: list[str]) -> list[str]:
    """Derive distinctive 1-hop cross-reference tokens from extracted DUT ports."""
    tokens: set[str] = set()
    for port in ports:
        # Collapse Chisel-generated io_<group>_<sub...> to both exact name and group name.
        if port.startswith("io_"):
            rest = port[3:]
            group = rest.split("_", 1)[0]
            if len(group) >= 4 and group.lower() not in _GENERIC_PORTS:
                tokens.add(group)
            if len(rest) >= 4 and rest.lower() not in _GENERIC_PORTS:
                tokens.add(rest)
        elif len(port) >= 4 and port.lower() not in _GENERIC_PORTS:
            tokens.add(port)
    return sorted(tokens)


def _extract_neighbors(
    dut_name: str,
    extracted_ports: list[str],
    neighbor_paths: list[Path] | None,
) -> list[dict]:
    """Cross-reference 1-hop neighbor files using only the DUT name and extracted ports."""
    if not neighbor_paths:
        return []
    distinct_ports = _neighbor_tokens_from_ports(extracted_ports)
    inst_re = re.compile(_NEW_INST_RE_TMPL.format(name=re.escape(dut_name))) if dut_name else None
    sv_inst_re = re.compile(rf"\b{re.escape(dut_name)}\s+(?:#\s*\([^;]*\)\s*)?([A-Za-z_]\w*)\s*\(") if dut_name else None
    dut_re = re.compile(rf"\b{re.escape(dut_name)}\b") if dut_name else None
    port_res = [(tok, re.compile(rf"\b{re.escape(tok)}\b")) for tok in distinct_ports[:64]]

    neighbors: list[dict] = []
    for np in neighbor_paths:
        if not np.is_file():
            continue
        nlines = np.read_text(encoding="utf-8", errors="ignore").splitlines()
        inst_vars: set[str] = set()
        for line in nlines:
            code = _strip_comments_and_strings(line)
            if inst_re:
                for m in inst_re.finditer(code):
                    inst_vars.add(m.group(1))
            if sv_inst_re:
                for m in sv_inst_re.finditer(code):
                    if m.group(1) not in {"if", "for", "while", "module"}:
                        inst_vars.add(m.group(1))

        refs: list[dict] = []
        matched_ports: set[str] = set()
        inst_ref_res = [re.compile(rf"\b{re.escape(v)}\s*\.\s*(?:io\s*\.\s*)?([A-Za-z_]\w*)") for v in sorted(inst_vars)]
        for nidx, raw in enumerate(nlines, 1):
            code = _strip_comments_and_strings(raw).strip()
            if not code:
                continue
            reasons: list[str] = []
            if dut_re and dut_re.search(code):
                reasons.append(f"dut:{dut_name}")
            for ire in inst_ref_res:
                for m in ire.finditer(code):
                    reasons.append(f"inst_port:{m.group(1)}")
                    matched_ports.add(m.group(1))
            if not reasons:
                for tok, pre in port_res:
                    if pre.search(code):
                        reasons.append(f"port:{tok}")
                        matched_ports.add(tok)
                        if len(reasons) >= 2:
                            break
            if reasons:
                refs.append({"line": nidx, "match": reasons[:3], "text": code[:200]})
        neighbors.append({
            "file": str(np),
            "dut_name_used": dut_name,
            "instances_found": sorted(inst_vars),
            "matched_ports": sorted(matched_ports)[:30],
            "reference_count": len(refs),
            "highlights": refs[:25],
        })
    return neighbors


def _extract_chisel_conditional_writes(
    lines: list[str],
    line_comments: dict[int, str],
) -> tuple[list[dict], list[dict]]:
    """Track ``Reg``/``RegInit`` writes inside ``when``/``if`` blocks and paired pipeline regs."""
    reg_decls: dict[str, dict] = {}
    reg_writes: dict[str, list[tuple[int, bool]]] = {}  # name -> [(line, is_conditional)]
    cond_stack: list[int] = []  # brace depths where conditional blocks open
    brace_depth = 0
    pending_cond = False
    paired_regs: dict[str, dict[str, list[dict]]] = {}
    cond_reg_candidates: list[dict] = []

    for idx, raw in enumerate(lines, 1):
        code = _strip_comments_and_strings(raw)
        stripped = code.strip()
        if not stripped:
            continue

        # Record register declarations.
        decl_match = _REG_DECL_RE.match(code)
        if decl_match:
            name, kind = decl_match.group(1), decl_match.group(2)
            reg_decls[name] = {
                "line": idx,
                "kind": kind,
                "has_reset": kind in {"RegInit"},
                "comment": _nearby_comment(line_comments, idx),
            }

        # Track paired valid/payload assignments using multi-line collection.
        if _REG_CALL_RE.search(code):
            stmt = _collect_statement(lines, idx)
            am = _CHISEL_ASSIGN_RE.match(stmt)
            if am:
                lhs, rhs = am.group(1), am.group(2)
                call_match = _REG_CALL_RE.search(rhs)
                if call_match:
                    rkind = call_match.group(1)
                    entry = {
                        "line": idx,
                        "lhs": lhs,
                        "kind": rkind,
                        "depth_est": _reg_nesting_depth(rhs, rkind),
                        "code": stmt[:220],
                        "nearby_comment": _nearby_comment(line_comments, idx),
                    }
                    split = _split_signal_role(lhs)
                    if split:
                        base_key, role = split
                        paired_regs.setdefault(base_key, {}).setdefault(role, []).append(entry)
                    if rkind == "RegEnable":
                        cond_reg_candidates.append({
                            "line": idx,
                            "kind": "conditional_reg",
                            "signal": lhs,
                            "code": stmt[:220],
                            "nearby_comment": entry["nearby_comment"],
                            "verification_status": "clue_only_verify_in_sim",
                            "_rank": 2 if entry["nearby_comment"] else 3,
                        })

        # Track plain Reg/RegInit `:=` writes and whether they occur inside when/if blocks.
        if ":=" in code:
            lhs_token = stripped.split(":=", 1)[0].strip()
            base_var = re.split(r"[.(]", lhs_token, maxsplit=1)[0].strip()
            if base_var in reg_decls and reg_decls[base_var]["kind"] in {"Reg", "RegInit"}:
                is_cond = bool(cond_stack) or bool(_BLOCK_START_RE.match(stripped))
                reg_writes.setdefault(base_var, []).append((idx, is_cond))

        # Update conditional brace tracking.
        opens_cond = bool(_BLOCK_START_RE.search(code))
        if opens_cond and "{" in code:
            cond_stack.append(brace_depth)
            pending_cond = False
        elif opens_cond:
            pending_cond = True
        elif pending_cond and "{" in code:
            cond_stack.append(brace_depth)
            pending_cond = False

        brace_depth += code.count("{") - code.count("}")
        while cond_stack and brace_depth <= cond_stack[-1]:
            cond_stack.pop()

    # Build conditional-only register update candidates.
    stale_candidates: list[dict] = []
    for name, info in reg_decls.items():
        if info["kind"] not in {"Reg", "RegInit"}:
            continue
        writes = reg_writes.get(name, [])
        if not writes:
            continue
        unconditional = [ln for ln, is_cond in writes if not is_cond]
        conditional = [ln for ln, is_cond in writes if is_cond]
        if conditional and not unconditional:
            rank = 0 if not info["has_reset"] else 1
            stale_candidates.append({
                "line": info["line"],
                "kind": "no_reset_conditional_only_reg" if not info["has_reset"] else "conditional_only_reg_update",
                "signal": name,
                "has_reset": info["has_reset"],
                "write_lines": conditional[:12],
                "nearby_comment": info["comment"],
                "verification_status": "clue_only_verify_in_sim",
                "_rank": rank,
            })

    stale_candidates.extend(cond_reg_candidates)
    stale_candidates.sort(key=lambda row: (row["_rank"], row["line"]))
    for row in stale_candidates:
        row.pop("_rank", None)

    # Detect valid vs payload pipeline mismatches regardless of order or blank lines.
    conflicts: list[dict] = []
    for base_key, roles in sorted(paired_regs.items()):
        valid_entries = roles.get("valid")
        if not valid_entries:
            continue
        payload_roles = [r for r in roles if r != "valid"]
        for prole in sorted(payload_roles):
            for ve in valid_entries:
                for pe in roles[prole]:
                    if ve["kind"] != pe["kind"]:
                        conflicts.append({
                            "signal_group": base_key,
                            "lines": sorted([ve["line"], pe["line"]]),
                            "kind": "valid_vs_payload_pipeline_mismatch",
                            "verification_status": "clue_only_verify_in_sim",
                            "detail": (
                                f"{ve['lhs']} uses {ve['kind']} (line {ve['line']}) while "
                                f"{pe['lhs']} uses {pe['kind']} (line {pe['line']})"
                            ),
                            "nearby_comment": (ve["nearby_comment"] or pe["nearby_comment"])[:200],
                        })
                    elif ve["kind"] == "RegNext" and ve["depth_est"] != pe["depth_est"]:
                        conflicts.append({
                            "signal_group": base_key,
                            "lines": sorted([ve["line"], pe["line"]]),
                            "kind": "valid_vs_payload_depth_mismatch",
                            "verification_status": "clue_only_verify_in_sim",
                            "detail": (
                                f"{ve['lhs']} has RegNext depth~{ve['depth_est']} (line {ve['line']}) while "
                                f"{pe['lhs']} has RegNext depth~{pe['depth_est']} (line {pe['line']})"
                            ),
                            "nearby_comment": (ve["nearby_comment"] or pe["nearby_comment"])[:200],
                        })
    return stale_candidates, conflicts


def extract_scala_clues(scala_path: Path, neighbor_paths: list[Path] | None = None, sv_path: Path | None = None) -> dict:
    """Extract general deterministic quasi-spec clues from a Chisel/Scala module."""
    lines = scala_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    line_comments, semantic_comments = _collect_comments_by_line(lines)
    assertions: list[dict] = []
    for idx, raw in enumerate(lines, 1):
        code = _strip_comments_and_strings(raw).strip()
        if code and _CHISEL_ASSERT_RE.search(code):
            stmt = _collect_statement(lines, idx)
            assertions.append({"line": idx, "code": stmt[:240], "nearby_comment": _nearby_comment(line_comments, idx)})

    stale_candidates, conflicts = _extract_chisel_conditional_writes(lines, line_comments)
    dut_name, chisel_ports = _extract_chisel_dut_ports(lines, preferred_stem=scala_path.stem)
    dut_name = dut_name or scala_path.stem

    sv_ports: list[str] = []
    if sv_path and sv_path.is_file():
        sv_text = sv_path.read_text(encoding="utf-8", errors="ignore")
        _sv_mod, sv_ports = _extract_sv_header(sv_text)

    combined_ports = sorted(set(chisel_ports) | set(sv_ports))
    neighbors = _extract_neighbors(dut_name, combined_ports, neighbor_paths)

    payload = {
        "schema_version": 2,
        "language": "chisel",
        "trust": "quasi-spec-clue (NOT basis: confirmed)",
        "source_file": str(scala_path),
        "module_name": dut_name,
        "line_count": len(lines),
        "extracted_ports": chisel_ports[:80],
        "comments": semantic_comments[:60],
        "assertions": assertions[:40],
        "stale_candidates": stale_candidates[:50],
        "conflicts": conflicts[:25],
        "neighbors": neighbors,
    }
    if sv_ports:
        payload["sv_ports"] = sv_ports[:120]
    return payload


def extract_sv_clues(sv_path: Path, neighbor_paths: list[Path] | None = None) -> dict:
    """Extract general deterministic quasi-spec clues directly from standalone SystemVerilog."""
    text = sv_path.read_text(encoding="utf-8", errors="ignore")
    lines = text.splitlines()
    module_name, ports = _extract_sv_header(text)
    module_name = module_name or sv_path.stem
    line_comments, semantic_comments = _collect_comments_by_line(lines)

    assertions: list[dict] = []
    stale_candidates: list[dict] = []
    in_always = False
    always_depth = 0
    if_depth = 0
    seen_cond_regs: dict[str, set[int]] = {}
    uncond_regs: set[str] = set()

    for idx, raw in enumerate(lines, 1):
        code = _strip_comments_and_strings(raw).strip()
        if not code:
            continue
        if _SV_ASSERT_RE.search(code):
            assertions.append({"line": idx, "code": code[:220], "nearby_comment": _nearby_comment(line_comments, idx)})

        if _ALWAYS_RE.search(code):
            in_always = True
            always_depth = 0
            if_depth = 0
        if in_always:
            has_if = bool(re.search(r"\bif\s*\(", code))
            if has_if:
                if_depth += 1
            for m in _SV_NBA_RE.finditer(code):
                sig = m.group(1)
                if if_depth > 0:
                    seen_cond_regs.setdefault(sig, set()).add(idx)
                else:
                    uncond_regs.add(sig)
            begins = len(re.findall(r"\bbegin\b", code))
            ends = len(re.findall(r"\bend\b", code))
            always_depth += begins - ends
            if has_if and begins == 0 and ";" in code:
                # Single-statement if (...) sig <= val; closes immediately after ';'.
                if_depth = max(0, if_depth - 1)
            if ends and if_depth > 0 and always_depth <= 1:
                if_depth = max(0, if_depth - ends)
            if always_depth <= 0 and (";" in code or ends) and not re.search(r"\balways", code):
                if begins == 0 and if_depth == 0:
                    in_always = False

    for sig, wlines in sorted(seen_cond_regs.items()):
        if sig not in uncond_regs:
            stale_candidates.append({
                "line": min(wlines),
                "kind": "sv_conditional_only_nba",
                "signal": sig,
                "write_lines": sorted(wlines)[:12],
                "verification_status": "clue_only_verify_in_sim",
            })

    neighbors = _extract_neighbors(module_name, ports, neighbor_paths)
    return {
        "schema_version": 2,
        "language": "systemverilog",
        "trust": "quasi-spec-clue (NOT basis: confirmed)",
        "source_file": str(sv_path),
        "module_name": module_name,
        "line_count": len(lines),
        "sv_ports": ports[:120],
        "comments": semantic_comments[:60],
        "assertions": assertions[:40],
        "stale_candidates": stale_candidates[:50],
        "conflicts": [],
        "neighbors": neighbors,
    }


def extract_sv_hint_signals(sv_path: Path, max_bytes: int = 131072) -> list[str]:
    """Return all top-level declared port names from a SystemVerilog module header."""
    text = sv_path.read_text(encoding="utf-8", errors="ignore")[:max_bytes]
    _, ports = _extract_sv_header(text)
    return ports


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract deterministic Chisel/SV quasi-spec clues.")
    parser.add_argument("--scala", type=Path, help="Primary Chisel/Scala file for the DUT")
    parser.add_argument("--sv", type=Path, help="Primary or generated SystemVerilog file for the DUT")
    parser.add_argument("--neighbor", action="append", default=[], type=Path, help="1-hop neighbor Scala/SV files")
    parser.add_argument("--source-commit", default="", help="Optional RTL commit SHA recorded for traceability")
    parser.add_argument("--out", required=True, type=Path, help="Output JSON clue file")
    args = parser.parse_args()

    if not args.scala and not args.sv:
        parser.error("Provide at least one of --scala or --sv")

    if args.scala:
        payload = extract_scala_clues(args.scala, args.neighbor, sv_path=args.sv)
    else:
        payload = extract_sv_clues(args.sv, args.neighbor)

    if args.source_commit:
        payload["source_commit"] = args.source_commit
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"Wrote {args.out}: lang={payload['language']}, module={payload['module_name']}, "
        f"comments={len(payload['comments'])}, assertions={len(payload['assertions'])}, "
        f"stale_candidates={len(payload['stale_candidates'])}, conflicts={len(payload['conflicts'])}, "
        f"neighbors={len(payload['neighbors'])}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
