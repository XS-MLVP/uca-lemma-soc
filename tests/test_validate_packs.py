"""Validate all lemma packs in this monorepo against the JSON schema and ToffeeUT loader."""

from pathlib import Path
import json
import re
import sys

import pytest
import yaml


REPO = Path(__file__).resolve().parents[1]
PACKAGES = REPO / "src/uca_lemma_soc/packs"
SRC = REPO / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
SCHEMA = json.loads((REPO / "schema/lemma.schema.json").read_text(encoding="utf-8"))

# Allow validating directly against the isolated ToffeeUT worktree when present.
TOFFEE_SRC = REPO.parent / "UCAgent-lemma-exp/ucagent/applications/ToffeeUT/src"
if TOFFEE_SRC.is_dir() and str(TOFFEE_SRC) not in sys.path:
    sys.path.insert(0, str(TOFFEE_SRC))


def test_all_packs_match_schema_and_have_unique_ids():
    manifests = sorted(PACKAGES.rglob("manifest.yaml"))
    assert manifests, "expected at least one lemma pack manifest"
    global_ids: dict[str, str] = {}
    required = set(SCHEMA["required"])
    allowed = set(SCHEMA["properties"])
    for manifest_path in manifests:
        manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
        lemmas_file = manifest_path.parent / manifest["lemmas_file"]
        raw = yaml.safe_load(lemmas_file.read_text(encoding="utf-8"))
        assert isinstance(raw.get("lemmas"), list) and raw["lemmas"]
        for card in raw["lemmas"]:
            assert required <= set(card), f"{card.get('id')} missing {required - set(card)}"
            assert set(card) <= allowed, f"{card.get('id')} has extra fields {set(card) - allowed}"
            assert card.get("best_layer") in {"ut", "formal", "it", "system", "static"}, f"{card.get('id')} missing/invalid best_layer"
            assert re.match(SCHEMA["properties"]["id"]["pattern"], card["id"])
            assert card["pack"] == manifest["pack_id"]
            assert card["version"] == manifest["version"], f"{card['id']} version {card['version']} != manifest {manifest['version']}"
            assert card["id"] not in global_ids, f"duplicate id {card['id']}"
            global_ids[card["id"]] = manifest["pack_id"]


def test_all_packs_have_no_project_or_ticket_leaks():
    forbidden = (
        "msInfo", "occWayMask", "freeWayMask_s3", "finalReplOH", "refillRetry",
        "retryFastFwd", "metaOnHit", "replResp", "Slice RequestArb", "全部 8 路",
        "W0", "W5", "XiangShan", "CoupledL2", "OpenNCB", "XSCache", "kmhv3", "kmhv2",
        "6b2a1487", "6b2a14f9", "6b2a1519", "6b2a1877", "6af68203", "6afe7188",
        "6ad760f1", "6acdc979", "6b054d0c", "6af6b093",
        "lanxin", "sophgo", "spacemit", "bosc_iommu", "OpenIOMMU", "Spec06",
        "NEMU", "PLDM", "veriops", "xs_ruyi", "io_subsys", "kmhv2r2",
        "UncacheSkidBuffer", "WayLookup", "PTWFilter", "MemRegCache", "VSegmentUnit",
        "NewCSR", "VecRegionModule",
    )
    for yaml_file in sorted(PACKAGES.rglob("lemmas.yaml")):
        text = yaml_file.read_text(encoding="utf-8")
        leaked = [tok for tok in forbidden if tok in text]
        assert not leaked, f"{yaml_file} contains project-specific terms: {leaked}"


def test_cache_pack_is_general_and_comprehensive():
    cache_yaml = (PACKAGES / "cache/lemmas.yaml").read_text(encoding="utf-8")
    raw = yaml.safe_load(cache_yaml)
    ids = [c["id"] for c in raw["lemmas"]]
    assert len(ids) == 38
    for orig in (
        "L-CACHE-INVALID-FIRST-01",
        "L-CACHE-RETRY-NO-OCC-01",
        "L-CACHE-CONC-WAY-MUTEX-01",
        "L-CACHE-REFILL-ERR-SUPPRESS-01",
        "L-CACHE-REPL-UPDATE-GATE-01",
    ):
        assert orig in ids


def test_all_packs_load_and_auto_hint_through_toffee_ut_registry():
    pytest.importorskip("toffee_ut.lemmas")
    from toffee_ut.lemmas import build_lemma_hint, load_selected_lemmas, render_lemma_index

    pack_dirs = sorted(p.parent for p in PACKAGES.rglob("manifest.yaml"))
    expected_counts = {
        "cache": 38,
        "tilelink": 14,
        "axi4": 16,
        "chi": 17,
        "riscv-csr": 19,
        "riscv-cbo": 11,
        "riscv-mmu": 16,
        "riscv-mem": 17,
        "riscv-inst": 13,
        "riscv-vec": 11,
        "aia": 9,
        "debug": 10,
        "ooo-pipe": 7,
        "power-reset": 6,
        "fpu": 6,
        "riscv-pmp": 4,
        "io-periph": 5,
        "riscv-iommu": 5,
        "ras": 3,
    }
    loaded, available = load_selected_lemmas(sorted(expected_counts), extra_paths=pack_dirs)
    assert set(expected_counts) <= set(available)
    assert sum(len(p.lemmas) for p in loaded) == 21 + sum(expected_counts.values())
    assert sum(len(p.lemmas) for p in loaded) == 248
    for pid, cnt in expected_counts.items():
        assert len(available[pid].lemmas) == cnt, f"{pid}: got {len(available[pid].lemmas)}"
        subset, _ = load_selected_lemmas([pid], extra_paths=pack_dirs)
        assert len(render_lemma_index(subset)) < 9500

    # Verify layers filtering hides out-of-UT items cleanly while keeping UT items.
    filtered_hint, _, _ = build_lemma_hint(
        ["power-reset"], extra_paths=pack_dirs, auto_hint=False, layers=["ut"]
    )
    assert "L-PWR-ISO-SUPPLY-01" not in filtered_hint
    assert "移交对应验证层" in filtered_hint
    assert "L-RST-CLEAN-01" in filtered_hint

    # Auto-hint suggests relevant packs without force-loading them.
    cases = [
        ("module Directory(output io_replResp_bits_way, input io_msInfo_0_valid);", "cache"),
        ("output io_meta_dirty;", "cache"),
        ("module L1ICache(input refill_req);", "cache"),
        ("input wb_ready, cmo_valid, snoop_req;", "cache"),
        ("module TLBridge(input tl_in_a_opcode, output tl_out_d_grantack);", "tilelink"),
        ("module AxiBridge(input awvalid, input awcache, output bresp);", "axi4"),
        ("module ChiNode(input rxreq_txnid, output txrsp_resperr, output compack);", "chi"),
        ("module NewCSR(input menvcfg, output mtval2, input mret);", "riscv-csr"),
        ("module CboUnit(input cbo_zero_valid, input fencei);", "riscv-cbo"),
        ("module L2TLB(input hgatp, input pte_pbmt, input sfence_valid);", "riscv-mmu"),
        ("module Atomics(input lrsc_valid, input amo_cmd);", "riscv-mem"),
        ("module DecodeStage(input vtype_vill, output jalr_target);", "riscv-inst"),
        ("module VecUnit(input vsetvli_en, output vstart, input vlseg);", "riscv-vec"),
        ("module ImsicFile(input seteipnum, output vstopi, input eidelivery);", "aia"),
        ("module DebugModule(input dcsr, input ndmreset, output trstn);", "debug"),
        ("module RenameUnit(input rob_idx, output snapshot_en, input regcache);", "ooo-pipe"),
        ("module PwrCtl(input pwrdn_req, output iso_en, input resetgen);", "power-reset"),
        ("module FpUnit(input fflags_in, output fpsqrt_out, input fcvt_op);", "fpu"),
        ("module PmpUnit(input pmpcfg_0, input pmpaddr_0, output pma_ok);", "riscv-pmp"),
        ("module SysTimer(input mtimecmp, output vstimecmp, input xbar_sel);", "io-periph"),
        ("module IoMmuTop(input iommu_en, output iotlb_hit, input ddtp);", "riscv-iommu"),
        ("module RasBank(input reri_valid, output errrec_prio);", "ras"),
    ]
    for sig_text, expect_pack in cases:
        hint, default_loaded, suggestions = build_lemma_hint(
            [], extra_paths=pack_dirs, auto_hint=True, signal_text=sig_text
        )
        assert [p.manifest.pack_id for p in default_loaded] == ["core-rtl"]
        assert any(pid == expect_pack for pid, _ in suggestions), f"{sig_text!r} -> {suggestions}"
        assert expect_pack in hint and "不自动加载" in hint

    for neg in (
        "module DirectMux(input direct_en, output always_ok);",
        "module WebCam(input webcam_en, input eccentric);",
    ):
        _, _, neg_sugg = build_lemma_hint([], extra_paths=pack_dirs, auto_hint=True, signal_text=neg)
        assert not neg_sugg, f"unexpected hint for {neg!r}: {neg_sugg}"


def test_extractor_has_no_hardcoded_bug_or_module_names():
    extractor_src = (REPO / "scripts/extract_chisel_context.py").read_text(encoding="utf-8")
    forbidden = (
        "freeWayMask", "occWayMask", "finalReplOH", "chosenOH", "refillRetry",
        "release2Cycle", "replResp", "retryFastFwd", "req.bits.refill",
        "Directory", "LoadQueueRAR", "RequestArb",
    )
    found = [tok for tok in forbidden if tok in extractor_src]
    assert not found, f"extractor contains hardcoded bug/module names: {found}"


def test_generalized_chisel_extractor_on_unseen_synthetic_module(tmp_path):
    sys.path.insert(0, str(REPO / "scripts"))
    import extract_chisel_context as ext

    dut = tmp_path / "PacketArb.scala"
    dut.write_text(
        """
class PacketArb extends Module {
  val io = IO(new Bundle {
    val inStream = Flipped(Decoupled(UInt(16.W)))
    val grantQueue = Decoupled(UInt(16.W))
    val stallMode = Input(Bool())
  })
  /* NOTE: stall latency must remain aligned across pipeline stages */
  val stickyMask = Reg(UInt(4.W))
  val resettableCnt = RegInit(0.U(4.W))
  resettableCnt := 0.U
  when(io.stallMode) {
    stickyMask := 1.U
    resettableCnt := resettableCnt + 1.U
  }

  // Reversed order with blank line and comment between valid and payload.
  fooPipe.valid := RegNext(io.inStream.valid, false.B)

  // Payload updates only when enabled.
  fooPipe.bits := RegEnable(
    io.inStream.bits,
    io.inStream.valid
  )

  barValid := RegNext(RegNext(io.inStream.valid))
  barData := RegNext(io.inStream.bits)

  assert(!io.stallMode || stickyMask =/= 0.U, "sticky must be set")
}
""",
        encoding="utf-8",
    )
    neighbor = tmp_path / "TopCluster.scala"
    neighbor.write_text(
        """
class TopCluster extends Module {
  val uArb = Module(new PacketArb)
  uArb.io.grantQueue.ready := true.B
  val unusedWire = grantQueue
}
""",
        encoding="utf-8",
    )

    clues = ext.extract_scala_clues(dut, [neighbor])
    assert clues["module_name"] == "PacketArb"
    assert clues["trust"] == "quasi-spec-clue (NOT basis: confirmed)"
    assert any("stall latency" in c["text"] for c in clues["comments"])
    assert len(clues["assertions"]) == 1

    kinds = {c["signal_group"]: c["kind"] for c in clues["conflicts"]}
    assert kinds.get("fooPipe") == "valid_vs_payload_pipeline_mismatch"
    assert kinds.get("bar") == "valid_vs_payload_depth_mismatch"

    stale_by_sig = {c["signal"]: c["kind"] for c in clues["stale_candidates"]}
    assert stale_by_sig.get("stickyMask") == "no_reset_conditional_only_reg"
    assert "resettableCnt" not in stale_by_sig

    assert len(clues["neighbors"]) == 1
    nb = clues["neighbors"][0]
    assert nb["instances_found"] == ["uArb"]
    assert "grantQueue" in nb["matched_ports"]
    assert nb["reference_count"] >= 2


def test_generalized_sv_extractor_standalone(tmp_path):
    sys.path.insert(0, str(REPO / "scripts"))
    import extract_chisel_context as ext

    sv = tmp_path / "fifo_ctl.sv"
    sv.write_text(
        """
module fifo_ctl(
  input logic clk,
  input logic rst_n,
  input logic push_en,
  output logic [3:0] level_q
);
  // TODO: verify overflow assumption under backpressure
  logic [3:0] hold_tag;
  logic [3:0] cleared_each_cycle;
  always_ff @(posedge clk) begin
    cleared_each_cycle <= 4'd0;
    if (push_en) hold_tag <= level_q;
    level_q <= cleared_each_cycle;
  end
  assert property (@(posedge clk) level_q <= 4'd8);
endmodule
""",
        encoding="utf-8",
    )
    top = tmp_path / "subsys_top.sv"
    top.write_text("module subsys_top;\n  fifo_ctl u_ctl(.clk(clk), .push_en(en));\nendmodule\n", encoding="utf-8")

    clues = ext.extract_sv_clues(sv, [top])
    assert clues["language"] == "systemverilog"
    assert clues["module_name"] == "fifo_ctl"
    assert clues["sv_ports"] == ["clk", "level_q", "push_en", "rst_n"]
    assert len(clues["assertions"]) == 1
    stale_sigs = {c["signal"] for c in clues["stale_candidates"]}
    assert "hold_tag" in stale_sigs
    assert "cleared_each_cycle" not in stale_sigs
    assert "level_q" not in stale_sigs
    assert clues["neighbors"][0]["instances_found"] == ["u_ctl"]


def test_single_wheel_entry_points_match_bundled_packs():
    import importlib
    import tomllib
    import uca_lemma_soc

    pj = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    assert pj["project"]["name"] == "uca-lemma-soc"
    assert pj["project"]["license"] == "Apache-2.0"
    eps = pj["project"]["entry-points"]["ucagent.lemma_packs"]
    assert sorted(eps) == uca_lemma_soc.list_packs()
    assert len(eps) == 19
    for pack_id, target in eps.items():
        mod_name, fn_name = target.split(":")
        getter = getattr(importlib.import_module(mod_name), fn_name)
        resolved = getter()
        assert resolved == PACKAGES / pack_id
        assert (resolved / "manifest.yaml").is_file()


def test_bundled_skills_api_entry_point_and_cli(capsys):
    import importlib
    import tomllib
    import uca_lemma_soc
    from uca_lemma_soc import cli

    pj = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    skill_eps = pj["project"]["entry-points"]["ucagent.skill_packages"]
    assert list(skill_eps) == ["uca-lemma-soc"]
    mod_name, fn_name = skill_eps["uca-lemma-soc"].split(":")
    sroot = getattr(importlib.import_module(mod_name), fn_name)()
    assert sroot == uca_lemma_soc.skill_root() and sroot.is_dir()

    assert uca_lemma_soc.list_skills() == ["uca-lemma-authoring", "uca-lemma-soc"]
    res = uca_lemma_soc.query_skill("uca-lemma-soc")
    assert res["ok"] is True and res["sections"] and "L-CACHE-INVALID-FIRST-01" in res["content"]
    sec = uca_lemma_soc.read_skill("uca-lemma-soc", section="2")
    assert "快速接入与接口调用" in sec
    bad = uca_lemma_soc.query_skill("uca-lemma-soc", section="999")
    assert bad["ok"] is False

    assert cli.main(["skill", "--list"]) == 0
    assert "uca-lemma-soc" in capsys.readouterr().out
    assert cli.main(["skill", "--name", "uca-lemma-authoring", "--section", "2"]) == 0
    assert "洁净室与版权底线" in capsys.readouterr().out
    assert cli.main(["show", "L-CACHE-INVALID-FIRST-01", "--json"]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown["id"] == "L-CACHE-INVALID-FIRST-01"
