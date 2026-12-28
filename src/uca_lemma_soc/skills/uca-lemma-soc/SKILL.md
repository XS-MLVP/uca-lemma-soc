---
name: uca-lemma-soc
description: 使用 uca-lemma-soc 的 19 个洁净室 Tier-1 CPU/缓存/互联/ISA/SoC 约束引理包：在 UCAgent / ToffeeUT 中按需选包、按 best_layer 路由移交、撰写防自证豁免的 lemma_dispositions，并用引理模板定位和报告 RTL 缺陷。
license: Apache-2.0
---

# 用 uca-lemma-soc 约束引理验证 RTL

约束引理是与功能规格**正交**的横切底线约束：**绝不放入 `inputs/`，绝不计入 `FC/CK` 的 `basis: confirmed` 数量**。安装 `uca-lemma-soc` 后会注册全部 19 个 `ucagent.lemma_packs` 入口，但不会强制加载，必须显式按需启用。

## 快速接入与接口调用

```python
import uca_lemma_soc

uca_lemma_soc.list_packs()                     # 19 个可用包 ID
uca_lemma_soc.pack_dir("cache")                # 指向 manifest.yaml / lemmas.yaml 目录
uca_lemma_soc.query_skill("uca-lemma-soc")     # 直接读取本技能（支持 section="2"）
uca_lemma_soc.find_lemma("L-CACHE-INVALID-FIRST-01")
```

CLI 直接调用：

```bash
uca-lemma-soc skill --list
uca-lemma-soc skill --name uca-lemma-soc --section "2"
uca-lemma-soc packs --layer ut,formal
uca-lemma-soc show L-CACHE-INVALID-FIRST-01
```

在 `UCAgent` / `ToffeeUT` 中：
- 配置 `runtime_options.ut_lemma_packs=["cache", ...]` 显式加载目标包（未安装 wheel 时可配 `ut_lemma_pack_paths`）。
- 配置 `runtime_options.ut_lemma_layers=["ut", "formal"]` 聚焦单模块可落地条目（留空 `null` 则显示完整 `[Layer]` 列）。
- 工具调用：`UTProject(action="lemmas")` 查索引与未加载包建议；`UTProject(action="lemmas", lemma_ids=["L-..."])` 展开完整卡片；`UTProject(action="lemmas", skill="uca-lemma-soc")` 直接读取本技能。

## 按任务选包与分层路由

| 任务或模块特征 | 优先加载包 | 关键边界 |
|---|---|---|
| Cache / Directory / MSHR / 替换 / ECC / 预取 | `cache` | 重点检查 `invalid-first`、retry 幽灵占用、同组并发路互斥、陈旧掩码复用、CMO 副作用门控 |
| TileLink / AXI4 / CHI 互联与桥接 | `tilelink`、`axi4`、`chi` | 严格区分通道握手、顺序/ID 约束、`RetryAck/PCrdGrant` 活锁、错误传播 |
| RISC-V CSR / CBO / MMU / 访存 / 指令 / 向量 / PMP / IOMMU | `riscv-csr`、`riscv-cbo`、`riscv-mmu`、`riscv-mem`、`riscv-inst`、`riscv-vec`、`riscv-pmp`、`riscv-iommu` | 需核对规范原文或作为 `basis: confirmed` 依据时，另配 `uca-lemma-riscv-spec` |
| AIA / PLIC / Debug / Sdtrig / RAS RERI | `aia`、`debug`、`ras` | 触发器、间接 CSR、中断竞态与错误记录覆写优先级按卡片 `trigger_recipe` 构造 |
| 乱序流水 / FPU / 电源复位 / 外设 DMA | `ooo-pipe`、`fpu`、`power-reset`、`io-periph` | 跨时钟域、电源隔离、多模块联动按 `best_layer` 诚实移交 |

**`best_layer` 路由规则**：
- `ut`：单模块 UT 主攻目标，必须落入检查点与定向/随机测试。
- `formal`：建议 BMC/SVA，同时在 UT 中尽量构造定向角点压测。
- `it` / `system` / `static`：超出单模块 UT 边界时显式记录移交，不要脑造脆弱 mock 凑绿灯。

## 规格处置与缺陷报告纪律

1. **Design Spec `lemma_dispositions`**：对每条评估引理登记 `APPLIES` / `WAIVED` / `NOT_APPLICABLE`：
   - `WAIVED` **严禁以“当前 RTL 如此”自证**，必须引用上游生产/消费逻辑、协议条款或配置合同证据。
   - `NOT_APPLICABLE` 须写明哪条 `applies_when` 条件不成立。
2. **TestPlan 展开**：对所有 `APPLIES` 引理先展开完整卡片，将其 `trigger_recipe` 与 `observation_points` 落入 `invariant` / `CH-*:guarantee` 检查点；禁止用从 RTL 推导的 `inferred` 模型覆盖引理断言。
3. **缺陷报告**：真实 DUT 违反引理时保留 `FAIL` 与 FST 波形，引用 `<ID> (<pack>@<version>)` 并要求修复或书面豁免。

需要新增或修改本仓库引理包时，读取同包技能 `uca-lemma-authoring`（`uca-lemma-soc skill --name uca-lemma-authoring`）。
