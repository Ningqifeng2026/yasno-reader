# Changelog

格式参照 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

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
