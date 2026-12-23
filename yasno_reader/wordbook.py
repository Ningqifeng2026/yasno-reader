# -*- coding: utf-8 -*-
"""生词本（0.3.0）：持久化到本机 JSON 文件 + 导出（词表 / Anki / 生词本专项练习）。

网页里的生词本原来只存在浏览器的 localStorage；0.3.0 起同时存一份到本机 JSON 文件
（默认 ``~/.yasno_reader/wordbook.json``，可用环境变量 ``YASNO_READER_WORDBOOK`` 覆盖路径，
``YASNO_READER_HOME`` 覆盖目录），于是命令行、重启浏览器、换设备（同机）都还在。

命令行：::

    python -m yasno_reader wordbook list
    python -m yasno_reader wordbook add "краси́вый"
    python -m yasno_reader wordbook remove "красивый"
    python -m yasno_reader wordbook clear
    python -m yasno_reader wordbook export -o anki.tsv          # Anki TSV
    python -m yasno_reader wordbook words                       # 每行一个原形（给 yasno-drill --words）
    python -m yasno_reader wordbook drill -o drill.html         # 调 yasno-drill 出专项练习
    python -m yasno_reader wordbook drill --kinds decl,comp,short --count 20 -o forms.html

服务端：``GET /api/wordbook`` / ``POST /api/wordbook``（整表保存）/ ``POST /api/export/drill``。
"""

from __future__ import annotations

import json
import os
import unicodedata
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

DRILL_KINDS = ("stress", "aspect", "cloze", "decl", "comp", "short")
DEFAULT_DRILL_TITLE = "Yasno Drill · 生词本专项"
DEFAULT_DRILL_COUNT = 20
MAX_CARDS = 5000


def drill_kinds() -> Tuple[str, ...]:
    """默认专项题型：已装 yasno-drill 的 ``LEX_KINDS``（0.5.0 起八种，多了动词变位 / 过去时）。

    装的是旧版 yasno-drill（没有 ``LEX_KINDS`` 或不含新题型）就回退到 0.3.0 的六种
    ``DRILL_KINDS``，免得把新版题型名传给旧版 ``build_lexicon_questions`` 触发 ValueError。
    """
    try:
        from yasno_drill.lexicon import LEX_KINDS

        kinds = tuple(str(k).strip() for k in LEX_KINDS if str(k).strip())
    except Exception:  # noqa: BLE001
        return DRILL_KINDS
    return kinds or DRILL_KINDS


class DrillUnavailable(RuntimeError):
    """生词本专项练习不可用（没装 yasno-drill / yasno-corpus，或生词本里的词不在词库）。"""


def default_path() -> str:
    """生词本 JSON 路径：``$YASNO_READER_WORDBOOK`` > ``$YASNO_READER_HOME/wordbook.json`` > ``~/.yasno_reader/wordbook.json``。"""
    env = (os.environ.get("YASNO_READER_WORDBOOK") or "").strip()
    if env:
        return os.path.abspath(os.path.expanduser(env))
    home = (os.environ.get("YASNO_READER_HOME") or "").strip()
    base = os.path.abspath(os.path.expanduser(home)) if home else os.path.join(os.path.expanduser("~"), ".yasno_reader")
    return os.path.join(base, "wordbook.json")


def _strip_marks(text: str) -> str:
    """去掉组合重音符（краси́вый -> красивый）并把 ё 折成 е；不动 й 等其它字母。"""
    text = (text or "").replace("\u0301", "").replace("\u0300", "").replace("\u0341", "")
    return text.replace("ё", "е").replace("Ё", "Е")


def card_key(card: Dict[str, object]) -> str:
    """同一张卡的判重键（小写、去重音符）：优先 lemma，其次 word，再次 accented。"""
    raw = str(card.get("lemma") or card.get("word") or card.get("accented") or "").strip()
    return _strip_marks(raw).strip().casefold()


def lemma_of(card: Dict[str, object]) -> str:
    """给 yasno-drill --words 用的原形（无重音、小写）。"""
    return card_key(card)


def dedupe_cards(cards: Iterable[Dict[str, object]]) -> List[Dict[str, object]]:
    """按 `card_key` 去重（保留第一次出现的）；非 dict 项忽略。"""
    out: List[Dict[str, object]] = []
    seen = set()
    for c in cards or ():
        if not isinstance(c, dict):
            continue
        k = card_key(c)
        if not k or k in seen:
            continue
        seen.add(k)
        out.append(dict(c))
    return out


def words_of(cards: Iterable[Dict[str, object]]) -> List[str]:
    """生词本里的原形列表（去重、保序、无重音小写）。"""
    return [card_key(c) for c in dedupe_cards(cards)]


def words_text(cards: Iterable[Dict[str, object]]) -> str:
    """每行一个原形的文本（就是 `yasno_drill --words` 能读的格式）。"""
    ws = words_of(cards)
    return ("\n".join(ws) + "\n") if ws else ""


class Wordbook:
    """本机 JSON 文件里的生词本：``{"version": 1, "updated": "...", "cards": [...]}``。"""

    def __init__(self, path: Optional[str] = None):
        self.path = os.path.abspath(os.path.expanduser(path or default_path()))

    # ---------------------------------------------------------------- 存取
    def load(self) -> List[Dict[str, object]]:
        """读出生词本；文件不存在 / 坏掉时返回空列表（不抛异常）。"""
        if not os.path.exists(self.path):
            return []
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return []
        cards = data.get("cards") if isinstance(data, dict) else data
        if not isinstance(cards, list):
            return []
        return dedupe_cards(cards)

    def save(self, cards: Iterable[Dict[str, object]]) -> int:
        """整表保存（原子写：先写 .tmp 再 replace）；返回保存后的条数。"""
        clean = dedupe_cards(cards)[:MAX_CARDS]
        parent = os.path.dirname(self.path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        tmp = self.path + ".tmp"
        payload = {
            "version": 1,
            "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "count": len(clean),
            "cards": clean,
        }
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)
        return len(clean)

    # ---------------------------------------------------------------- 增删查
    def list(self) -> List[Dict[str, object]]:
        return self.load()

    def count(self) -> int:
        return len(self.load())

    def add(self, card: Dict[str, object]) -> bool:
        """加一张卡；已存在（按 lemma / word 去重）则返回 False。"""
        if not isinstance(card, dict) or not card_key(card):
            return False
        cards = self.load()
        if any(card_key(c) == card_key(card) for c in cards):
            return False
        cards.append(dict(card))
        self.save(cards)
        return True

    def add_many(self, cards: Iterable[Dict[str, object]]) -> int:
        """批量加（去重），返回实际新增的条数。"""
        cur = self.load()
        seen = {card_key(c) for c in cur}
        added = 0
        for c in cards or ():
            if not isinstance(c, dict):
                continue
            k = card_key(c)
            if not k or k in seen:
                continue
            seen.add(k)
            cur.append(dict(c))
            added += 1
        if added:
            self.save(cur)
        return added

    def remove(self, word: str) -> int:
        """按 word / lemma（忽略重音、大小写）删卡；返回删掉的条数。"""
        key = _strip_marks(str(word or "")).strip().casefold()
        if not key:
            return 0
        cards = self.load()
        keep = [c for c in cards if card_key(c) != key]
        removed = len(cards) - len(keep)
        if removed:
            self.save(keep)
        return removed

    def clear(self) -> int:
        """清空生词本；返回清掉的条数。"""
        n = self.count()
        if n:
            self.save([])
        return n

    def words(self) -> List[str]:
        return words_of(self.load())

    # ---------------------------------------------------------------- 导出
    def export_words(self) -> str:
        return words_text(self.load())

    def export_anki(self) -> str:
        """Anki TSV（复用 anki.to_anki_tsv）。"""
        from .anki import to_anki_tsv

        return to_anki_tsv(self.load())

    def drill(self, count: Optional[int] = None, kinds: Optional[Sequence[str]] = None,
              seed: Optional[int] = None, fmt: str = "html",
              title: str = DEFAULT_DRILL_TITLE) -> str:
        """用生词本出 yasno-drill 专项练习（HTML / TSV / JSON 文本）。"""
        return build_drill(self.load(), count=count, kinds=kinds, seed=seed, fmt=fmt, title=title)


# ---------------------------------------------------------------- 与 yasno-drill 联动

def drill_available() -> bool:
    """yasno-drill（+ yasno-corpus 词库）能不能用。"""
    try:
        from yasno_drill.lexicon import lexicon_available

        if not lexicon_available():
            return False
        from yasno_drill import build_lexicon_questions  # noqa: F401
        from yasno_drill import render  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def build_drill(cards: Iterable[Dict[str, object]], count: Optional[int] = None,
                kinds: Optional[Sequence[str]] = None, seed: Optional[int] = None,
                fmt: str = "html", title: str = DEFAULT_DRILL_TITLE) -> str:
    """给生词本出词库专项练习（重音 / 体对应 / 挖空 / 变格 / 比较级 / 短尾 / 动词变位 / 过去时，默认全出）。

    需要装 ``yasno-drill`` 与 ``yasno-corpus``；生词本里的词必须能在词库里找到。
    不可用时抛 :class:`DrillUnavailable`。
    """
    try:
        from yasno_drill import build_lexicon_questions, render
    except Exception as exc:  # noqa: BLE001
        raise DrillUnavailable(
            "生词本专项练习需要先安装 yasno-drill：pip install git+https://github.com/Ningqifeng2026/yasno-drill.git"
        ) from exc

    ws = words_of(cards)
    if not ws:
        raise DrillUnavailable("生词本是空的，先加几个词再出练习")
    if count is None:
        count = min(40, max(10, len(ws) * 2))
    title = title or DEFAULT_DRILL_TITLE
    qs = build_lexicon_questions(
        count=int(count),
        seed=seed,
        kinds=tuple(kinds) if kinds else drill_kinds(),
        words=ws,
    )
    if not qs:
        raise DrillUnavailable(
            "生词本里的词在 yasno-corpus 词库里没有匹配到题目（需要装 yasno-corpus，且词的原形要在 3555 条的详细词库里）"
        )
    return render(qs, fmt, title=title)
