# -*- coding: utf-8 -*-
"""FastAPI 服务：静态阅读页 + /api/* 接口。

    python -m yasno_reader serve            # 默认 http://127.0.0.1:8765

接口：
    GET  /                     阅读页（yasno_reader/web/index.html）
    GET  /api/health           依赖自检
    POST /api/analyze          {"text": "..."} -> 每个 token 的释义卡
    POST /api/import?name=x.epub   请求体是文件原始字节 -> Document JSON（TXT/MD/HTML/EPUB/PDF）
    POST /api/export/anki      {"cards": [...]} -> Anki TSV 附件
    POST /api/translate        {"text": "..."} -> 可选本地 T5 整句翻译

0.3.0 生词本：
    GET  /api/wordbook                       读本机持久化的生词本 {"cards": [...], "count": n}
    POST /api/wordbook                        {"cards": [...]} 整表保存（去重；空数组 = 清空）
    POST /api/export/drill                     {"cards": [...], "count": 20, "kinds": [...], "seed": 7, "format": "html"}
                                              -> 用生词本出的 yasno-drill 专项练习附件（html / tsv / json）
"""

from __future__ import annotations

import os
from typing import Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, Response

from . import __version__, anki, translate
from .analyzer import Analyzer
from .reader import DocumentError, load_document_bytes
from .wordbook import MAX_CARDS, DrillUnavailable, Wordbook, build_drill, drill_available

WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
MAX_UPLOAD_BYTES = 30 * 1024 * 1024
MAX_TEXT_CHARS = 20000
MAX_CARDS = 5000


def create_app(analyzer: Optional[Analyzer] = None) -> FastAPI:
    app = FastAPI(title="Yasno Reader", version=__version__, docs_url="/api/docs", redoc_url=None)
    state = {"analyzer": analyzer}

    def get_analyzer() -> Analyzer:
        if state["analyzer"] is None:
            state["analyzer"] = Analyzer()
        return state["analyzer"]

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        path = os.path.join(WEB_DIR, "index.html")
        if not os.path.exists(path):
            raise HTTPException(status_code=500, detail="缺少 web/index.html")
        with open(path, "r", encoding="utf-8") as fh:
            return HTMLResponse(fh.read(), headers={"Cache-Control": "no-store"})

    @app.get("/api/health")
    def health() -> dict:
        a = get_analyzer()
        return {
            "ok": True,
            "version": __version__,
            "morph": "pymorphy3" if a.morph.available else "unavailable",
            "stress_backend": a.stress.backend_hint(),
            "dict_size": len(a.dictionary),
            "stress_corpus_lexicon": a.stress.corpus_lexicon_size(),
            "ruaccent_error": a.stress.last_error,
            "t5_configured": bool(translate.model_name()),
            "wordbook": Wordbook().count(),
            "drill_available": drill_available(),
        }

    @app.post("/api/analyze")
    async def analyze(request: Request) -> dict:
        try:
            payload = await request.json()
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=400, detail="请求体必须是 JSON") from exc
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="请求体必须是 JSON 对象")
        text = str(payload.get("text") or "")
        if len(text) > MAX_TEXT_CHARS:
            raise HTTPException(status_code=413, detail="文本过长（单次最多 %d 字符）" % MAX_TEXT_CHARS)
        a = get_analyzer()
        try:
            items = a.analyze_tokens(text)
        except RuntimeError as exc:  # 例如没装 pymorphy3
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        words = sum(1 for it in items if it.get("is_word"))
        return {"items": items, "count": words}

    @app.post("/api/import")
    async def import_document(request: Request, name: str = Query("document.txt")) -> dict:
        data = await request.body()
        if not data:
            raise HTTPException(status_code=400, detail="文件是空的")
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="文件太大（上限 30 MB）")
        try:
            doc = load_document_bytes(data, name)
        except DocumentError as exc:
            raise HTTPException(status_code=415, detail=str(exc)) from exc
        return doc.to_dict()

    @app.post("/api/export/anki")
    async def export_anki(request: Request) -> Response:
        try:
            payload = await request.json()
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=400, detail="请求体必须是 JSON") from exc
        cards = payload.get("cards") if isinstance(payload, dict) else None
        if not isinstance(cards, list):
            raise HTTPException(status_code=400, detail="cards 必须是数组")
        clean_cards = [c for c in cards if isinstance(c, dict)][:MAX_CARDS]
        if not clean_cards:
            raise HTTPException(status_code=400, detail="生词本是空的")
        tsv = anki.to_anki_tsv(clean_cards)
        return Response(
            content=tsv,
            media_type="text/tab-separated-values; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="yasno_reader_anki.tsv"'},
        )

    @app.post("/api/translate")
    async def translate_text(request: Request) -> dict:
        try:
            payload = await request.json()
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=400, detail="请求体必须是 JSON") from exc
        text = str(payload.get("text") or "") if isinstance(payload, dict) else ""
        if len(text) > MAX_TEXT_CHARS:
            raise HTTPException(status_code=413, detail="文本过长")
        return translate.translate_sentence(text)

    # ------------------------------------------------------------ 生词本（0.3.0）
    @app.get("/api/wordbook")
    def get_wordbook() -> dict:
        cards = Wordbook().list()
        return {"cards": cards, "count": len(cards)}

    @app.post("/api/wordbook")
    async def save_wordbook(request: Request) -> dict:
        try:
            payload = await request.json()
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=400, detail="请求体必须是 JSON") from exc
        cards = payload.get("cards") if isinstance(payload, dict) else None
        if not isinstance(cards, list):
            raise HTTPException(status_code=400, detail="cards 必须是数组")
        clean = [c for c in cards if isinstance(c, dict)][:MAX_CARDS]
        n = Wordbook().save(clean)
        return {"ok": True, "count": n}

    @app.post("/api/export/drill")
    async def export_drill(request: Request) -> Response:
        try:
            payload = await request.json()
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=400, detail="请求体必须是 JSON") from exc
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="请求体必须是 JSON 对象")
        cards = payload.get("cards")
        if not isinstance(cards, list):
            raise HTTPException(status_code=400, detail="cards 必须是数组")
        clean = [c for c in cards if isinstance(c, dict)][:MAX_CARDS]
        if not clean:
            raise HTTPException(status_code=400, detail="生词本是空的")
        fmt = str(payload.get("format") or "html").strip().lower()
        if fmt not in ("html", "tsv", "json"):
            raise HTTPException(status_code=400, detail="format 只能是 html / tsv / json")
        count = payload.get("count")
        if count is not None:
            try:
                count = int(count)
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail="count 必须是整数") from None
            count = max(1, min(count, 200))
        kinds = payload.get("kinds")
        if isinstance(kinds, str):
            kinds = [k.strip() for k in kinds.split(",") if k.strip()]
        if kinds is not None and not isinstance(kinds, list):
            raise HTTPException(status_code=400, detail="kinds 必须是数组或逗号分隔字符串")
        seed = payload.get("seed")
        if seed is not None:
            try:
                seed = int(seed)
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail="seed 必须是整数") from None
        if not drill_available():
            raise HTTPException(
                status_code=503,
                detail="生词本专项练习不可用：需要安装 yasno-drill 与 yasno-corpus（pip install ...）",
            )
        try:
            text = build_drill(clean, count=count, kinds=kinds, seed=seed, fmt=fmt)
        except DrillUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        media = {
            "html": ("text/html; charset=utf-8", "yasno_reader_drill.html"),
            "tsv": ("text/tab-separated-values; charset=utf-8", "yasno_reader_drill.tsv"),
            "json": ("application/json; charset=utf-8", "yasno_reader_drill.json"),
        }[fmt]
        return Response(
            content=text,
            media_type=media[0],
            headers={"Content-Disposition": 'attachment; filename="%s"' % media[1]},
        )

    return app


app = create_app()
