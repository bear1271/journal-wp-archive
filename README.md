# Journal & Working Papers Archive

本地结构化的期刊目录 + 摘要库：政治学 Top 3、经济学 Top 5（含 AEA 子刊，并对 2000 年前回溯）、NBER 工作论文、arXiv econ.* / cs.GT。
只保存**元数据 + 摘要 + 原文链接**，不保存全文。

> 本仓库只包含采集/建库/检索脚本与文档，**不包含抓取到的数据**（摘要版权归各自权利人，数据保留在本地 `catalog/`）。按下方步骤可完整复现。

## 收录范围

| 类别 | 期刊 | ISSN | 起始年 |
|---|---|---|---|
| PS Top 3 | American Political Science Review | 0003-0554 | 1906 |
| PS Top 3 | American Journal of Political Science | 0092-5853（含旧刊号 0026-3397，1957–1965） | 1957 |
| PS Top 3 | The Journal of Politics | 0022-3816 | 1939 |
| Econ Top 5 | American Economic Review | 0002-8282 | 1911 |
| Econ Top 5 | Econometrica | 0012-9682 | 1933 |
| Econ Top 5 | Journal of Political Economy | 0022-3808 | 1892 |
| Econ Top 5 | The Quarterly Journal of Economics | 0033-5533 | 1886 |
| Econ Top 5 | The Review of Economic Studies | 0034-6527 | 1933 |
| AEA 子刊 | AEJ: Applied / Macro / Micro / Economic Policy | 1945-7782 / 1945-7707 / 1945-7669 / 1945-7731 | 创刊起 |
| AEA 子刊 | AER: Insights | 2640-205X | 创刊起 |
| 工作论文 | NBER Working Papers | — | 全量（1973 起） |
| 工作论文 | arXiv econ.EM / econ.GN / econ.TH / cs.GT | — | 全量 |

书评（book review）、Review Essay / Review Article 栏目、front/back matter、editorial notes、corrigendum 等非研究内容已剔除（规则见 `scripts/fetch_crossref.py`）。
AER 的 May "Papers and Proceedings" 属于 AER 正刊期内，含在内；2018 年起独立出版的 *AEA Papers and Proceedings*（ISSN 2574-0768）不在范围内。

**2000 年前回溯**：Econometrica/JPE/QJE/ReStud/JOP/APSR/AJPS/AER 均回溯至创刊（题录为主）。旧刊摘要在数据源中普遍缺失，仅 AER 1991–1998 通过 RePEc 获得摘要，其余 2000 年前条目 `abstract` 为 null。

## 数据源

- **期刊（创刊–今）**：Crossref REST API（元数据、摘要；摘要缺失时用 OpenAlex 的 inverted abstract 补齐）。
- **AER 1911–1990**：Crossref/JSTOR DOI 无覆盖，改用 OpenAlex Works API 抓取题录（需 API key，见下）。
- **AER 1991–1998 摘要**：AEA 官方 RePEc/ReDIF 档案（`aeaweb.org/RePEc/aea/aecrev/`），按标题合并补全摘要。
- **NBER**：官方批量元数据 CSV（`data.nber.org/nber_paper_chapter_metadata`），含完整摘要、JEL、已发表版本 DOI。
- **arXiv**：官方 export API，按 `econ.EM / econ.GN / econ.TH / cs.GT` 分类全量收割（cs.GT 覆盖算法博弈论、机制设计、社会选择等方向）。按年份切分查询以绕过 export API 深分页限制（start ≥ 10000 返回 500）。

## 数据规模（最近一次构建）

| 指标 | 数值 |
|---|---|
| 论文总数 | 121,799 |
| 有摘要 | 93,300（76.6%） |
| 来源构成 | crossref 47,613 · openalex 3,464 · repec 1,381 · arxiv 33,237 · nber 36,104 |

arXiv 与 NBER 摘要覆盖率 100%；AEJ 各刊与 AER:Insights 100%；老牌期刊 2000 年前条目多为题录、无摘要（数据源限制）。逐刊明细见 `python scripts/report.py`。

## 目录结构

```
catalog/                     # 数据（本仓库不提交）
  political_science/{apsr,ajps,jop}/{year}.jsonl
  economics/{aer,econometrica,jpe,qje,restud,aej-*,aer-insights}/{year}.jsonl
  working_papers/nber/{year}.jsonl
  working_papers/arxiv/{year}.jsonl
index/papers.sqlite          # SQLite FTS5 全文索引（可重建，不提交）
toc/                         # 每期「目录 + 摘要」Markdown（可重建，不提交）
.cache/                      # 原始批量文件缓存（可重建，不提交）
schema.json                  # 记录字段说明
manifest.json                # 各源同步时间、条数、摘要缺失统计
scripts/                     # 抓取/建索引/检索脚本
```

每条记录一行 JSON，字段见 `schema.json`。`catalog/` 是唯一事实来源，`index/` 与 `toc/` 均可随时重建。

## 环境要求

- Python 3.10+（仅标准库，无第三方依赖）
- SQLite 需支持 FTS5（Python 自带版本即可）

可选环境变量：

```bash
export OPENALEX_API_KEY=...   # 仅 AER 1911–1990 回溯需要；匿名额度耗尽会返回 401
```

免费 key 申请：`POST https://api.openalex.org/api-keys`（需邮箱验证），约 $1/天额度。切勿把 key 写进代码或提交。

## 使用

```bash
# 1. 期刊全量（各刊创刊–2026，含 OpenAlex 摘要补齐）
python scripts/fetch_crossref.py

# 单本/单年调试
python scripts/fetch_crossref.py --journals qje --from-year 2024 --to-year 2024 --dry-run

# 1b. 2000 年前回溯
python scripts/fetch_openalex_legacy.py            # AER 1911–1990 题录（需 OPENALEX_API_KEY）
python scripts/fetch_repec_aer.py                  # AER 1991–1998 摘要

# 2. NBER 全量（首次自动下载 ~55MB 官方 CSV 到 .cache/nber/）
python scripts/build_nber.py

# 3. arXiv econ.* / cs.GT 全量
python scripts/fetch_arxiv.py

# 4. 修复源数据 mojibake（幂等，可反复跑）
python scripts/fix_mojibake.py

# 5. 重建索引 + 目录页 + 覆盖率报告
python scripts/build_index.py
python scripts/render_toc.py
python scripts/report.py

# 6. 检索
python scripts/search.py "monetary policy" --journal qje,restud --from-year 2015
python scripts/search.py "tariff" --source nber --json
```

## 增量更新

各抓取脚本都可重复运行，按 DOI / 论文编号幂等覆盖：

```bash
python scripts/fetch_crossref.py --from-year 2025   # 只刷近两年
python scripts/build_nber.py --refresh              # 重新拉官方批量 CSV
python scripts/fetch_arxiv.py                       # 全量重收（arXiv 无增量参数，量小）
python scripts/fix_mojibake.py                      # 源数据可能再次引入乱码
python scripts/build_index.py && python scripts/render_toc.py
```

建议每月跑一次，或用 Windows 任务计划程序定时执行。注意抓取脚本**串行执行**（它们都会读写 `manifest.json`，并发运行会互相覆盖统计信息）。

## 已知限制

- **摘要覆盖**：2000 年后基本齐全；2000 年前多数期刊只有题录（JSTOR 时代 Crossref 不提供摘要）。
- **书评剔除**是启发式规则（标题 `<i>…</i>. By …`、页数 ≤3 等），极少数短评或综述可能误判。
- **mojibake**：NBER/Crossref 源数据存在双重编码；`fix_mojibake.py` 自动修复可逆部分，少数源数据丢字节的（如 "Òscar Jordà"）用人工核对过的修正表处理。
- 不抓取出版社网页全文；摘要与元数据版权归各自权利人，仅供个人研究检索，公开分发前请自行评估授权。
