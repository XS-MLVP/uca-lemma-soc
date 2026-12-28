---
name: uca-lemma-authoring
description: 在 uca-lemma-soc 中新增、扩充、校验或发版洁净室 Apache-2.0 约束引理包，确保零版权原文复制、零内部项目/工单泄漏、best_layer 标注准确且通过 CI 门禁。
license: Apache-2.0
---

# 编写与维护 uca-lemma-soc 引理包

## 洁净室与版权底线

1. **原创表述**：全部卡片须用原创工程表述编写，**禁止直接拷贝任何受版权保护或 CC-BY-4.0 规范 PDF 原文**（官方 PDF 独立放在 `uca-lemma-riscv-spec`）。
2. **零项目/工单泄漏**：不得出现内部项目名、缺陷单号或特定仓库私有信号名（`tests/test_validate_packs.py` 强制黑名单校验）。
3. **与功能规格正交**：引理只写跨设计通用的不变量/底线约束，不替代具体 DUT 的功能设计规格。

## 目录与卡片契约

- 包目录：`src/uca_lemma_soc/packs/<pack_id>/{manifest.yaml,lemmas.yaml}`。
- 字段契约见仓库根目录 `schema/lemma.schema.json`，每张卡片必须包含：`id`、`pack`、`version`、`title`、`applies_when`、`statement`、`exceptions_and_waivers`、`trigger_recipe`、`observation_points`、`violation_severity_hint`、`best_layer`（`ut`/`formal`/`it`/`system`/`static`）、`source_ref`、`bug_report_template`。
- 新增 pack 时，同步在 `src/uca_lemma_soc/__init__.py` 导出 `get_<name>_pack()` 并在 `pyproject.toml` 的 `[project.entry-points."ucagent.lemma_packs"]` 登记。

## 本地校验与版本滚动

```bash
python -m pytest -q tests/test_validate_packs.py
python .github/scripts/check_pack_versions.py <X.Y.Z>
# 升级版本准备发版 PR 时可用 --apply 同步全部 19 个 manifest.yaml 与 lemmas.yaml：
# python .github/scripts/check_pack_versions.py <X.Y.Z> --apply
```

- 发版沿用 `UCAgent` / `picker` 风格：每个合入 `main` 的 PR 必须携带且仅携带 1 个标签：`release:patch`、`release:minor` 或 `release:major`（首个 `v0.1.0` 使用 `release:minor` 或 `release:major`）。
- 合并后 `.github/workflows/version.yml` 校验版本一致并打 `vX.Y.Z` tag，再触发 `.github/workflows/release.yml` 通过 PyPI Trusted Publishing（OIDC）自动发布 `uca-lemma-soc`。
