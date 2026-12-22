# Changelog

格式参照 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [0.2.0] — 2026-12-22

用 [yasno-corpus](https://github.com/Ningqifeng2026/yasno-corpus) v1.8.0 的**带重音详细词库**（`lexicon.tsv`，1862 条，A1–C2）给重音和释义兜底。

### Added

- 重音引擎新增词库兜底层（`stress.py`）：
  - `StressEngine(use_corpus=True)`（默认开；没装 `yasno-corpus` 自动忽略，`corpus_lexicon_size() == 0`）；
  - 查找顺序变为 `forms → lexicon/transfer → corpus-lexicon/corpus-transfer → ruaccent → ё → single-vowel → unknown`；
  - 新增 `stress_source` 取值：
    `corpus-lexicon`（词库词条原形，带组合锐音符 U+0301，如 `я́йцо`）与
    `corpus-transfer`（由词库原形迁移到变形词，重音留在公共词干内才迁移，如 `апельси́н → апельси́ны`；
    `огуре́ц → огурцы` 不迁移，仍为 `unknown`）；内置词形表 / 词典仍优先于词库；
  - 惰性加载：只有内置词典都没命中时才读词库；`StressEngine(use_corpus=False)` 可关闭。
- 释义兜底（`analyzer.py` / `dictionary.py`）：
  - 新增 `corpus_lexicon_rows()` 与 `corpus_lexicon_lookup(ru)`（大小写 / ё 不敏感）；
  - 核心词典与 corpus 专名译名都没命中时，按原形查 `lexicon.tsv`：
    `zh` 来自词库释义（`gloss_source = "corpus-lexicon"`），并补上词库例句（`examples`）与备注（`note`）。
- `info` / `/api/health` / `Analyzer.info()` 新增 `stress_corpus_lexicon` 字段（当前 1859 条可用：1862 条中 `в / с / к` 无重音不计）。
- 网页（`web/index.html`）：`corpus-lexicon` / `corpus-transfer` 的重音来源标签与 `corpus-lexicon` 释义来源标签；
  `corpus-transfer` 和 `transfer` 一样显示为迁移提示。
- README：重音来源表、释义查找顺序、语料库用法、已知限制同步；`pyproject.toml`：`corpus` 依赖改为 `yasno-corpus>=1.7.0`。

### Changed

- `StressEngine.__init__` 新增可选参数 `use_corpus: bool = True`（旧调用不受影响）。
- 测试 50 → 52 项：新增词库重音兜底（含大写保留、迁移、移出词干不猜）与卡片词库释义 / 例句 / 备注用例。

## [0.1.0] — 2026-12-22

从 [yasnosub](https://github.com/Ningqifeng2026/yasnosub) 拆出为独立仓库（原 `yasnosub/yasno_reader` 子包），功能与数据不变。

### Added

- 独立发行包 `yasno-reader`（Python 包 `yasno_reader`，控制台命令 `yasno-reader`，亦可用 `python -m yasno_reader`）：
  `serve`（本地网页 FastAPI）、`analyze`、`read`、`export-anki`、`info`。
- 形态还原（pymorphy3）＋中文语法标签；重音引擎（`forms → lexicon/transfer → ruaccent → ё → single-vowel → unknown`，附 `stress_source` 标注）；
  核心词典 578 词；轻量上下文消歧（все / всё / это / пришли）；Anki TSV 导出。
- 文档解析：TXT / Markdown / HTML / EPUB / 纯文本型 PDF（`pypdf` 可选）。
- 可选整句翻译：通过 `YASNO_T5_MODEL` 指定本地 T5 模型目录（默认关闭）。
- 可选专名规范译名：已安装或同级目录存在 [yasno-corpus](https://github.com/Ningqifeng2026/yasno-corpus) 时自动启用。
- 50 项 pytest 测试、GitHub Actions CI（Python 3.10 / 3.12）。
- 可选依赖分组：`accent`（ruaccent + torch）、`pdf`（pypdf）、`t5`（torch + transformers + sentencepiece）、`corpus`（yasno-corpus）、`dev`（pytest + httpx）。
