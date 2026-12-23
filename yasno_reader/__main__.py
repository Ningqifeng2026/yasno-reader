# -*- coding: utf-8 -*-
"""命令行入口：python -m yasno_reader <命令>

    info                                   环境/依赖自检
    analyze "текст" [--json]               逐词分析（重音、原形、语法、中文释义）
    read book.epub [--offset N --limit M]  按句阅读（只看文本）
    export-anki words.txt -o deck.tsv      把词表导成 Anki TSV
    wordbook list|add|remove|clear|words|export|drill  生词本（持久化 / 导出 / 出专项练习）（0.3.0）
    serve [--host --port]                  启动本地阅读页
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import List, Optional

from . import __version__


def _fix_console_encoding() -> None:
    for stream in (sys.stdout, sys.stderr):
        enc = getattr(stream, "encoding", "") or ""
        if enc.lower().replace("-", "") != "utf8" and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
            except Exception:  # noqa: BLE001
                pass


def cmd_info(args: argparse.Namespace) -> int:
    from .analyzer import Analyzer
    from .dictionary import FORMS_FILE, DATA_DIR
    from .dictionary import read_tsv, FORM_COLUMNS

    a = Analyzer()
    forms_count = 0
    forms_path = os.path.join(DATA_DIR, FORMS_FILE)
    if os.path.exists(forms_path):
        forms_count = len(read_tsv(forms_path, FORM_COLUMNS))
    info = {
        "version": __version__,
        "morph": "pymorphy3" if a.morph.available else "unavailable（pip install pymorphy3 pymorphy3-dicts-ru）",
        "stress_backend": a.stress.backend_hint(),
        "dict_size": len(a.dictionary),
        "dict_by_pos": a.dictionary.stats(),
        "stress_forms": forms_count,
        "stress_corpus_lexicon": a.stress.corpus_lexicon_size(),
    }
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0


def _read_text_arg(text: Optional[str]) -> str:
    if text:
        return text
    if not sys.stdin.isatty():
        return sys.stdin.read()
    return ""


def cmd_analyze(args: argparse.Namespace) -> int:
    from .analyzer import Analyzer

    text = _read_text_arg(args.text)
    if not text.strip():
        print("用法：python -m yasno_reader analyze \"текст\"（或从管道读入）", file=sys.stderr)
        return 2
    a = Analyzer(backend=args.backend)
    items = a.analyze_text(text)
    if args.json:
        print(json.dumps(items, ensure_ascii=False, indent=2))
        return 0
    if not items:
        print("没有找到俄语单词")
        return 0
    for it in items:
        surface = str(it.get("accented") or it.get("surface") or "")
        lemma = str(it.get("lemma") or "")
        lemma_acc = str(it.get("lemma_accented") or "")
        tag = str(it.get("tag_zh") or "")
        zh = str(it.get("zh") or "")
        if it.get("zh_alt"):
            zh = (zh + " / " + str(it["zh_alt"])) if zh else str(it["zh_alt"])
        line = "%-18s %-16s %-28s %s" % (surface, lemma_acc or lemma, tag, zh or "（未收录）")
        if it.get("stress_source") == "unknown" and len(surface) > 3:
            line += "   [重音待确认]"
        print(line.rstrip())
    return 0


def cmd_read(args: argparse.Namespace) -> int:
    from .reader import DocumentError, load_document

    try:
        doc = load_document(args.path)
    except DocumentError as exc:
        print("读取失败: %s" % exc, file=sys.stderr)
        return 1
    sents = doc.sentences()
    total = len(sents)
    start = max(0, args.offset)
    end = total if args.limit <= 0 else min(total, start + args.limit)
    print("# %s（%s，%d 章，%d 句）" % (doc.title, doc.source_format, len(doc.chapters), total))
    for i in range(start, end):
        print("%4d. %s" % (i + 1, sents[i]))
    if end < total:
        print("... 还有 %d 句，用 --offset %d 继续" % (total - end, end))
    return 0


def cmd_export_anki(args: argparse.Namespace) -> int:
    from .analyzer import Analyzer
    from .anki import write_anki_tsv

    if not os.path.exists(args.words):
        print("找不到词表文件: %s" % args.words, file=sys.stderr)
        return 1
    with open(args.words, "r", encoding="utf-8-sig") as fh:
        words: List[str] = []
        for line in fh:
            for w in line.replace(",", " ").split():
                w = w.strip()
                if w:
                    words.append(w)
    if not words:
        print("词表是空的", file=sys.stderr)
        return 1
    a = Analyzer(backend=args.backend)
    cards = []
    seen = set()
    for w in words:
        key = w.casefold()
        if key in seen:
            continue
        seen.add(key)
        item = a.analyze_word(w)
        item["word"] = item.get("surface")
        cards.append(item)
    n = write_anki_tsv(cards, args.out)
    print("已写入 %d 张卡片 -> %s" % (n, args.out))
    print("Anki 里：文件 -> 导入 -> 选这个文件（文件头已带 #deck:%s）" % "Yasno Reader")
    return 0


def cmd_wordbook(args: argparse.Namespace) -> int:
    from .wordbook import DrillUnavailable, Wordbook

    wb = Wordbook(getattr(args, "file", None))
    action = args.action
    if action == "list":
        cards = wb.list()
        if args.json:
            print(json.dumps(cards, ensure_ascii=False, indent=2))
            return 0
        if not cards:
            print("生词本是空的（%s）" % wb.path)
            return 0
        print("# 生词本 %d 条 — %s" % (len(cards), wb.path))
        for i, c in enumerate(cards, 1):
            surface = str(c.get("accented") or c.get("word") or c.get("lemma") or "")
            lemma = str(c.get("lemma") or "")
            tag = str(c.get("tag_zh") or c.get("pos_zh") or "")
            zh = str(c.get("zh") or c.get("zh_alt") or "")
            print("%3d. %-20s %-16s %-18s %s" % (i, surface, lemma, tag, zh))
        return 0
    if action == "add":
        raw = (args.word or "").strip()
        if not raw:
            print("用法：python -m yasno_reader wordbook add \"краси́вый\"", file=sys.stderr)
            return 2
        card = None
        try:
            from .analyzer import Analyzer

            item = Analyzer(backend=args.backend).analyze_word(raw)
            item["word"] = item.get("surface") or raw
            card = item
        except Exception:  # noqa: BLE001 — 没有词典/形态数据时退化成只存原词
            card = None
        if card is None:
            card = {"word": raw, "lemma": raw}
        added = wb.add(card)
        print(("已加入生词本：" if added else "生词本里已有：") + str(card.get("word") or raw))
        return 0
    if action == "remove":
        n = wb.remove(args.word)
        print(("已删除 %d 条：%s" % (n, args.word)) if n else ("生词本里没有：%s" % args.word))
        return 0 if n else 1
    if action == "clear":
        print("已清空 %d 条" % wb.clear())
        return 0
    if action == "words":
        text = wb.export_words()
        if args.out:
            with open(args.out, "w", encoding="utf-8") as fh:
                fh.write(text)
            print("已写入 %d 个原形 -> %s" % (len(wb.words()), args.out))
        else:
            sys.stdout.write(text)
        return 0
    if action == "export":
        fmt = args.format
        if fmt == "words":
            text = wb.export_words()
        elif fmt == "anki":
            text = wb.export_anki()
        else:  # json
            text = json.dumps(wb.list(), ensure_ascii=False, indent=2) + "\n"
        if args.out:
            encoding = "utf-8-sig" if (fmt == "anki" and args.bom) else "utf-8"
            with open(args.out, "w", encoding=encoding, newline="") as fh:
                fh.write(text)
            print("已导出 %d 张卡片（%s）-> %s" % (len(wb.list()), fmt, args.out))
        else:
            sys.stdout.write(text)
        return 0
    if action == "drill":
        if not wb.words():
            print("生词本是空的，先加几个词再出练习", file=sys.stderr)
            return 3
        try:
            kinds = None
            if args.kinds:
                try:
                    from yasno_drill.lexicon import parse_kinds

                    kinds = parse_kinds(args.kinds)
                except Exception:  # noqa: BLE001
                    kinds = [k.strip() for k in args.kinds.split(",") if k.strip()]
            text = wb.drill(count=args.count, kinds=kinds, seed=args.seed, fmt=args.format, title=args.title)
        except DrillUnavailable as exc:
            print(str(exc), file=sys.stderr)
            return 3
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        out = args.out or ("wordbook_drill." + ("tsv" if args.format == "tsv" else args.format))
        with open(out, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        print("已生成生词本专项练习 -> %s" % out)
        return 0
    print("未知的 wordbook 子命令：%s" % action, file=sys.stderr)
    return 2


def cmd_serve(args: argparse.Namespace) -> int:
    try:
        import uvicorn
    except ImportError:
        print("需要 uvicorn：pip install uvicorn fastapi", file=sys.stderr)
        return 1
    from .server import app

    print("Yasno Reader 阅读页: http://%s:%d  (Ctrl+C 退出)" % (args.host, args.port))
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="python -m yasno_reader",
        description="Yasno Reader —— 俄语精读阅读器（变格还原 + 重音 + 中文释义 + Anki 导出）",
    )
    ap.add_argument("--version", action="version", version="yasno_reader " + __version__)
    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("info", help="环境/依赖自检")
    p.set_defaults(func=cmd_info)

    p = sub.add_parser("analyze", help="逐词分析一段俄语")
    p.add_argument("text", nargs="?", default=None)
    p.add_argument("--json", action="store_true")
    p.add_argument("--backend", default="auto", choices=["auto", "ruaccent", "lexicon", "none"])
    p.set_defaults(func=cmd_analyze)

    p = sub.add_parser("read", help="读 TXT/MD/HTML/EPUB/PDF，按句输出")
    p.add_argument("path")
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--limit", type=int, default=20)
    p.set_defaults(func=cmd_read)

    p = sub.add_parser("export-anki", help="把词表导成 Anki TSV")
    p.add_argument("words", help="每行一个词的文本文件")
    p.add_argument("-o", "--out", default="yasno_reader_anki.tsv")
    p.add_argument("--backend", default="auto", choices=["auto", "ruaccent", "lexicon", "none"])
    p.set_defaults(func=cmd_export_anki)

    p = sub.add_parser("serve", help="启动本地阅读页")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("wordbook", help="生词本：持久化 / 导出 Anki / 导出词表 / 用生词本出 yasno-drill 专项练习（0.3.0）")
    p.add_argument("--file", default=None, help="生词本 JSON 路径（默认 ~/.yasno_reader/wordbook.json，可用 env YASNO_READER_WORDBOOK 覆盖）")
    wb = p.add_subparsers(dest="action", required=True)

    w = wb.add_parser("list", help="列出当前生词本（--json）")
    w.add_argument("--json", action="store_true")
    w.set_defaults(func=cmd_wordbook)

    w = wb.add_parser("add", help="加一个词（有词典数据时自动带上重音 / 释义 / 语法）")
    w.add_argument("word")
    w.add_argument("--backend", default="auto", choices=["auto", "ruaccent", "lexicon", "none"])
    w.set_defaults(func=cmd_wordbook)

    w = wb.add_parser("remove", help="按原形删词（忽略重音 / 大小写）")
    w.add_argument("word")
    w.set_defaults(func=cmd_wordbook)

    w = wb.add_parser("clear", help="清空生词本")
    w.set_defaults(func=cmd_wordbook)

    w = wb.add_parser("words", help="输出原形词表（每行一个；也就是 yasno-drill --words 能读的格式）")
    w.add_argument("-o", "--out", default=None)
    w.set_defaults(func=cmd_wordbook)

    w = wb.add_parser("export", help="导出 Anki TSV（--format anki）/ 原形词表（words）/ JSON")
    w.add_argument("--format", default="anki", choices=["anki", "words", "json"])
    w.add_argument("-o", "--out", default=None)
    w.add_argument("--bom", action="store_true", help="Anki TSV 也带 BOM（默认不带）")
    w.set_defaults(func=cmd_wordbook)

    w = wb.add_parser("drill", help="用生词本出 yasno-drill 词库专项练习（需要装 yasno-drill + yasno-corpus）")
    w.add_argument("-o", "--out", default=None, help="输出文件（默认 wordbook_drill.html / .tsv / .json）")
    w.add_argument("--count", type=int, default=None, help="题数（默认 min(40, max(10, 2×生词数))）")
    w.add_argument("--kinds", default=None,
                   help="题型：stress,aspect,cloze,decl,comp,short,conj,past（默认按已装 yasno-drill 的 LEX_KINDS 全出，八种；老版 yasno-drill 只有前六种）")
    w.add_argument("--seed", type=int, default=None)
    w.add_argument("--format", default="html", choices=["html", "tsv", "json"])
    w.add_argument("--title", default=None)
    w.set_defaults(func=cmd_wordbook)
    return ap


def main(argv: Optional[List[str]] = None) -> int:
    _fix_console_encoding()
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    sys.exit(main())
