# uca-lemma-soc

Standalone **single-wheel** Apache-2.0 distribution bundling 19 optional Tier-1 CPU, cache, interconnect, ISA, and SoC constraint lemma packs consumed by `UCAgent` / `ToffeeUT`.

- **License**: Apache-2.0 (`LICENSE`, `NOTICE.md`).
- **Clean-room boundary**: Pure static YAML data packs — **no verbatim copyrighted PDF text**, no private ticket IDs, and no project-specific RTL signal names.
- Open CC-BY-4.0 specification PDFs (such as official RISC-V manuals) live separately in `uca-lemma-riscv-spec` so normative spec inputs (`basis: confirmed`) stay cleanly separated from orthogonal constraint lemmas.
- Discovered via Python `entry_points(group="ucagent.lemma_packs")` or explicit `runtime_options.ut_lemma_pack_paths`.
- Loaded ONLY when explicitly opted into via `runtime_options.ut_lemma_packs`; `auto_match_hints` suggest packs without force-loading.
- Every lemma carries a primary `best_layer` tag (`ut` / `formal` / `it` / `system` / `static`) so `ToffeeUT` can focus on `ut` (and optionally `formal`) while honestly deferring multi-module, system, and static-signoff checks. Across all 20 packs (248 lemmas): **154 `ut`**, **45 `formal`**, **37 `it`**, **9 `static`**, **3 `system`**.
- Includes `scripts/extract_chisel_context.py` — a lightweight deterministic Chisel/Scala + SV quasi-spec clue extractor feeding `runtime_options.ut_analysis_sources`.

## Available Packs (19 Tier 1 packs, 227 lemmas; + Tier 0 `core-rtl@0.1.0` 21 lemmas = 248 total)

| Pack ID | Version | Kind | Count | Scope |
| --- | --- | --- | ---: | --- |
| `cache` | `0.1.0` | domain | 38 | Set-associative Cache / Directory / MSHR / Eviction / Replacement / Coherence / Transient / VNet / ECC RMW / Prefetch / Storage / Reset / CAM / Flush |
| `tilelink` | `0.1.0` | protocol | 14 | TileLink TL-UL / TL-UH / TL-C channel ordering, pending invariants, perm transitions, atomics, sink, burst, errors, `denied`/`corrupt` rules, multi-beat masks, IDs |
| `axi4` | `0.1.0` | protocol | 16 | AMBA AXI4 handshake, `ARESETn`, ID ordering, `AxCACHE`/Device, `AxPROT`, `AxLOCK`, narrow/`WRAP`/4KB bursts, `WSTRB=0`, no-`WID` order, early `BVALID`, errors, cancel, split, illegal addr |
| `chi` | `0.1.0` | protocol | 17 | Coherent hub `CompAck`, `RetryAck`/`PCrdGrant` livelock, `DBIDResp`, `ReadReceipt`, `RespErr`, `MemAttr`, `Order`/`Stash`, `Snp`, `Poison`/`DCT`, `SACTIVE`, `DataCheck`, `WriteNoSnpZero`/`WriteEvictFull`, `CleanSharedPersist`, `Atomic*` |
| `riscv-csr` | `0.1.0` | protocol | 19 | RISC-V `WARL`/`WPRI`, priv gates, deleg, exc/int prio, `xtval`/src, `xRET`, `Sscofpmf`/`Smcntrpmf` counters, pure-read CSR, `FS`/`VS`/`SD`, Trigger, AIA, gated shadow, int-safe, `Smstateen`, `Smrnmi`/`Smdbltrp` |
| `riscv-cbo` | `0.1.0` | protocol | 11 | RISC-V `Zicbom` / `Zicboz` / `Zicbop` / `FENCE.I` / `FENCE` / fire owner, cross-attr blocks, trigger & DMA coherence |
| `riscv-mmu` | `0.1.0` | protocol | 16 | RISC-V `Sv39/48/57`, `H` two-stage, `PBMT` conflict, `Svnapot`, `Bare`/`MPRV`, `PTW` coalesce, `A/D`, `Svadu` G-perm, `SFENCE.VMA`, `Svinval`, pointer masking, aux cache, fault retire |
| `riscv-mem` | `0.1.0` | protocol | 17 | RISC-V `LR/SC`/`Zawrs`, `AMO`, `Zacas`, `Zabha`, `Zicond`, `RVWMO` PPO/litmus, misaligned split/mask, forwarding, MMIO non-spec, sign-ext/NaN-box, kill, term mutex, commit-redir, replay ctx, violQ, NC fwd/err |
| `riscv-inst` | `0.1.0` | protocol | 13 | RISC-V cross-boundary `C`/32b fetch, illegal enc, `JALR`/EPC, redirect kill, RVV `vill`, `x0`, HINT/MOP, mixed fetch attrs, CFI tuple, RAS spec, `Zcmp`/`Zcb`, `Zfa`, `M` div/overflow & RV64 `*W` |
| `riscv-vec` | `0.1.0` | protocol | 11 | RISC-V Vector (RVV) `vset*` order, overlap/EMUL, widen/scalar, mask/reduction, segment/stride mem, trap isolation, per-element trigger, `vta`/`vma`/`vstart`, `vxrm`/`vxsat`, FOF elem 0, `vslideup`/`vrgather`/`vcompress`/`v0` |
| `aia` | `0.1.0` | protocol | 9 | RISC-V AIA (`IMSIC`, `APLIC`) and `PLIC`: ID bounds, indirect CSR no-hang, MSI races, `xtopi`/guest isolation, `eithreshold`/`0x40000000`, `domaincfg`/`mmsiaddrcfg`, `in_clrip`/`claimi`, APLIC lifecycle, PLIC gate/complete |
| `debug` | `0.1.0` | protocol | 10 | RISC-V Debug mode, halt/single-step, `DRET`, `dcsr` flags, JTAG/DM/async FIFO reset, SBA recovery, `Sdtrig` chain/`dmode`/`type=15`/`mcontrol6`/`etrigger` vs `tmexttrigger`, `tcontrol`/`textra`, `progbuf`/`abstractcmd` |
| `ooo-pipe` | `0.1.0` | domain | 7 | ISA-agnostic OOO backend: shared WB collision, non-renamed busy/snapshot, compressed/banked ROB accounting, operand cache & fusion gating, free-list/RAT rollback, wakeup/replay, epoch flush |
| `power-reset` | `0.1.0` | domain | 6 | Low-power drain/`WFI`/halt & power-cycle coherence, isolation clamp & always-on supply/PST, retention save/restore, power switch `ack` sequencing, async reset sync-release & ICG sticky error reset |
| `fpu` | `0.1.0` | domain | 6 | Scalar/vector IEEE-754 exception flags, multi-precision data/`fflags` alignment & opcode uniqueness, iterative div/sqrt FSM hygiene, tininess/subnormals, canonical NaN/`-0.0`/`fminm`, `Zfh`/`Zvfh`/`fcvt` saturation |
| `riscv-pmp` | `0.1.0` | protocol | 4 | Standalone RISC-V PMP/PMA rule consistency, `Smepmp` 16-row `MML`/`MMWP`/`RLB` truth table, `TOR` disabled predecessor/`NAPOT` grain/first-match, effective privilege (`MPRV`/`HLV*`/multi-elem/MPT) |
| `io-periph` | `0.1.0` | domain | 5 | Memory-mapped timer/comparator & unmapped access fault, `Sstc`/`htimedelta`/`STCE`/RV32 split writes, mutually exclusive multi-bus routing, DMA coherence/SG/abort recovery |
| `riscv-iommu` | `0.1.0` | protocol | 5 | Standalone RISC-V IOMMU denied-response exclusion, multi-stage recheck, NC slot reuse, `CQ`/`IOFENCE`, `FQ`/`PRQ` isolation, `Bare`/`Off` MSI & MRIF atomicity, IOATC cascade invalidation |
| `ras` | `0.1.0` | protocol | 3 | Standalone RISC-V RERI/RAS error-record priority/routing, `UEC>UED>CE` overwrite matrix/`mo`/`cec`/`ceco`, `else`/`rdip`/signaling interlock |

## Install & Usage with `UCAgent` / `ToffeeUT`

```bash
# Install single wheel locally (registers all 19 ucagent.lemma_packs entry points)
pip install -e .

# Or from PyPI (once v0.1.0 is published)
pip install uca-lemma-soc

# Or load selected packs directly from checkout without installing
# runtime_options:
#   ut_lemma_packs: ["cache"]
#   ut_lemma_pack_paths: ["/path/to/uca-lemma-soc/src/uca_lemma_soc/packs/cache"]
#   ut_lemma_layers: ["ut", "formal"]   # optional filter; omit/null to show full [Layer] column
```

## Agent Skills (Toffee-Style Bundled Skills & API)

Bundled inside the wheel under `src/uca_lemma_soc/skills/` and registered via `[project.entry-points."ucagent.skill_packages"]`:
- [uca-lemma-soc](src/uca_lemma_soc/skills/uca-lemma-soc/SKILL.md): pack selection, `best_layer` routing, anti-self-waiver `lemma_dispositions`, and bug reporting.
- [uca-lemma-authoring](src/uca_lemma_soc/skills/uca-lemma-authoring/SKILL.md): clean-room Apache-2.0 authoring, leak checks, and SemVer release steps.

Direct Python & CLI invocation:
```python
import uca_lemma_soc

uca_lemma_soc.list_skills()                     # ['uca-lemma-authoring', 'uca-lemma-soc']
uca_lemma_soc.query_skill("uca-lemma-soc")      # structured dict with sections & content
uca_lemma_soc.read_skill("uca-lemma-soc", section="2")
```
```bash
uca-lemma-soc skill --list
uca-lemma-soc skill --name uca-lemma-soc --section "2"
uca-lemma-soc packs --layer ut,formal
uca-lemma-soc show L-CACHE-INVALID-FIRST-01
```
When installed alongside `UCAgent` / `ToffeeUT`, skills auto-register into `ListSkill` and can also be queried via `UTProject(action="lemmas", skill="uca-lemma-soc")`.

## Versioning & Release (UCAgent / Picker Style)

- **Single-wheel SemVer driven by `setuptools-scm`** (`fallback_version = "0.1.0"`, tag pattern `vX.Y.Z`, `local_scheme = "no-local-version"`).
- **PR-label SemVer gate** (`.github/workflows/version.yml` + `.github/scripts/version_policy.py`):
  - Every PR targeting `main` must carry **exactly one** label: `release:patch`, `release:minor`, or `release:major` (first tag `v0.1.0` uses `release:minor` or `release:major`).
  - Before tagging, `.github/scripts/check_pack_versions.py` verifies all 19 `manifest.yaml` and `lemmas.yaml` versions match the release tag (pass `--apply` to sync during a release PR).
  - Merging to `main` pushes the annotated tag and dispatches `.github/workflows/release.yml`, which builds & `twine check --strict`s the single `uca-lemma-soc` wheel + sdist.
- **PyPI Trusted Publishing (OIDC)**:
  - Uses `pypa/gh-action-pypi-publish@release/v1` with `permissions: id-token: write` and GitHub environment `pypi` (zero stored API tokens).
  - Register **1** Pending Publisher (`uca-lemma-soc`) once in the PyPI UI (`pypi.org/manage/account/publishing/`); all subsequent releases are fully automated.

## Validation

```bash
python -m pytest -q tests/test_validate_packs.py
python .github/scripts/check_pack_versions.py 0.1.0
```
