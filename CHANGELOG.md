# Changelog

格式参照 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [0.4.0] — 2026-12-23

生词本专项跟进 [yasno-drill](https://github.com/Ningqifeng2026/yasno-drill) v0.5.0：默认题型动态取已装 yasno-drill 的 `LEX_KINDS`（含动词变位 / 过去时）。

### Added

- `wordbook.drill_kinds()`：返回默认专项题型——已装 yasno-drill 有 `LEX_KINDS` 就取它（0.5.0 起八种：加 `conj`、`past`），
  旧版没有 / 导入失败时回退 `DRILL_KINDS` 六种（不把新版题型名传给旧版 `build_lexicon_questions`）。
- `build_drill(..., kinds=None)` 与 `wordbook drill --kinds` 默认改走 `drill_kinds()`；显式 `--kinds` 仍按传入值。
- 测试 59 → 60：`test_wordbook_drill_default_kinds_include_verbs`（默认题型 = `LEX_KINDS`、给「делать」能出 `conj` / `past`）。
- CLI `wordbook drill --kinds` 帮助文本补 `conj / past` 说明；`README.md` 同步八种题型。

### Changed

- `pyproject.toml` / `__init__.__version__` → 0.4.0；依赖仍为 `yasno-drill>=0.4.0`（extra `drill` 不变，新题型是可选增强）。

## [0.3.0] — 2026-12-22

生词本持久化 + 生词本专项练习（联动 [yasno-drill](https://github.com/Ningqifeng2026/yasno-drill) v0.4.0 `--words`）。

### Added

- `wordbook.py`：服务端生词本 JSON（默认 `~/.yasno_reader/wordbook.json`，可用 `YASNO_READER_WORDBOOK` / `YASNO_READER_HOME` 改路径；
  临时文件 + `os.replace` 原子写入，最多 5000 张卡）。去重键优先 `lemma` → `word` → `accented`，只去掉组合重音 U+0301/U+0300/U+0341 并 `ё→е`、忽略大小写（**保留 `й`**）。
- `Wordbook` 类：`load/save/list/count/add/add_many/remove/clear/words/export_words/export_anki/drill`。
- 生词本专项练习：`build_drill(cards, count, kinds, seed, fmt, title)` 调 `yasno_drill.build_lexicon_questions(words=…)`，
  默认题型 `stress, aspect, cloze, decl, comp, short`，默认题数 `min(40, max(10, 2×生词数))`；缺 `yasno-drill` 抛 `DrillUnavailable`。
- CLI 新增 `yasno-reader wordbook` 子命令：`list`（`--json`）、`add`（自动解析重音/释义/语法）、`remove`、`clear`、`words -o`、
  `export --format anki|words|json`、`drill -o --count --kinds --seed --format html|tsv|json --title`（`--file` 指定生词本文件）。
- Web API：`GET /api/wordbook`、`POST /api/wordbook`、`POST /api/export/drill`；
  `/api/health` 新增 `wordbook`（条数）与 `drill_available`。
- 网页：左侧新增「生词本专项练习 (.html)」按钮；启动时 `GET /api/wordbook` 与 `localStorage` 按小写键合并，
  加词/删词后 `POST /api/wordbook` 回写服务端。
- `pyproject.toml` 新增可选 extra `drill = ["yasno-drill>=0.4.0"]`（`pip install "yasno-reader[drill]"`）。
- 测试 52 → 59：生词本去重与持久化、去重键保留 `й`、`wordbook` CLI 全流程、CLI 出练习、缺 yasno-drill 时的错误、
  `/api/wordbook` 与 `/api/export/drill`。

### Changed

- 网页「导出 Anki」改用 `cardsPayload()`，与服务端生词本结构一致。
- `__init__.py` 导出 `Wordbook`、`build_drill`、`drill_available`、`words_of`。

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
