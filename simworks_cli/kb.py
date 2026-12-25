"""Shared SimWorks knowledge-base reader and GUI-delegated sync.

The SimWorks desktop application owns and syncs the single shared local index
(``kb_index.json``). ``simworks-cli`` reads that shared index directly for fast
offline BM25 search / document lookup, and delegates ``kb sync`` to the running
application over its local GUI TCP bridge.
"""

from __future__ import annotations

import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any, Optional

from simworks_cli.config import CONFIG_DIR
from simworks_cli.runtime import RemoteSession, _pid_alive

_TOKEN_RE = re.compile(r"[a-z0-9_]+|[\u4e00-\u9fff]+", re.IGNORECASE)


def cache_path() -> Path:
    """Return the single shared kb_index.json path written by SimWorks desktop."""
    override = os.environ.get("SIMWORKS_KB_CACHE", "").strip()
    if override:
        return Path(override)
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "SimWorks" / "kb_index.json"
    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
        base = Path(local_app_data) if local_app_data else (Path.home() / "AppData" / "Local")
        return base / "SimWorks" / "kb_index.json"
    xdg = os.environ.get("XDG_CACHE_HOME", "").strip()
    base = Path(xdg) if xdg else (Path.home() / ".cache")
    return base / "simworks" / "kb_index.json"


def gui_bridge_path() -> Path:
    return CONFIG_DIR / "gui-bridge.json"


def rules_path() -> Path:
    """Return the shared chat_system.md rules/prompt file exported by SimWorks desktop."""
    return cache_path().parent / "chat_system.md"


def get_rules() -> dict[str, Any]:
    """Read the shared AI assistant rules/prompt file exported by SimWorks desktop."""
    p = rules_path()
    if not p.is_file():
        raise RuntimeError(
            f"Shared rules file not found at {p}. "
            "Please launch SimWorks FD Solutions (and open AI Assistant) once so it exports chat_system.md."
        )
    return {
        "path": str(p),
        "content": p.read_text(encoding="utf-8"),
    }


def normalize_url(url: str) -> str:
    s = url.strip().split("#", 1)[0].rstrip("/")
    s = s.replace("://www.simworks.net", "://simworks.net")
    return s


def infer_source(url: str) -> str:
    low = url.lower()
    if "script-commands" in low or "/script" in low:
        return "script"
    if "interconnect" in low:
        return "interconnect"
    if "/case" in low or "case-" in low or "/cases/" in low or "/examples/" in low:
        return "case"
    return "fd"


def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for m in _TOKEN_RE.finditer(text.lower()):
        seg = m.group(0)
        if seg[0] <= "\u007f":
            tokens.append(seg)
        else:
            for ch in seg:
                tokens.append(ch)
            for i in range(len(seg) - 1):
                tokens.append(seg[i : i + 2])
    return tokens


def _find_gui_bridge() -> Optional[dict[str, Any]]:
    env_port = os.environ.get("SIMWORKS_GUI_PORT", "").strip()
    if env_port.isdigit():
        return {"host": "127.0.0.1", "port": int(env_port), "pid": os.getppid()}

    p = gui_bridge_path()
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or not data.get("port"):
        return None
    pid = int(data.get("pid") or 0)
    if pid > 0 and not _pid_alive(pid):
        return None
    return {
        "host": str(data.get("host") or "127.0.0.1"),
        "port": int(data["port"]),
        "pid": pid,
    }


def _gui_bridge_available() -> bool:
    state = _find_gui_bridge()
    if not state:
        return False
    try:
        RemoteSession(state).ping()
        return True
    except Exception:  # noqa: BLE001
        return False


def sync_kb(*, force: bool = False) -> dict[str, Any]:
    """Ask the running SimWorks desktop application to sync the shared KB."""
    state = _find_gui_bridge()
    if not state:
        raise RuntimeError(
            "SimWorks desktop application is not running (no active GUI bridge). "
            "Please launch SimWorks FD Solutions and open AI Assistant to sync the shared knowledge base."
        )
    session = RemoteSession(state)
    res = session._rpc({"op": "kb_sync", "force": bool(force)})
    if not isinstance(res, dict):
        return {"cache_path": str(cache_path()), "result": res}
    return res


def load_index() -> dict[str, Any]:
    p = cache_path()
    if not p.is_file():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _require_index() -> dict[str, Any]:
    data = load_index()
    chunks = data.get("chunks")
    if not isinstance(chunks, list) or not chunks:
        raise RuntimeError(
            f"Shared knowledge-base index not found or empty at {cache_path()}. "
            "Please launch SimWorks FD Solutions (or run `simworks-cli kb sync` while the app is open)."
        )
    return data


def _articles_by_key(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    raw = data.get("articles")
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            key = str(item.get("key") or "").strip()
            if not key and item.get("url"):
                key = normalize_url(str(item["url"]))
            if key:
                out[key] = item
    return out


def search_kb(
    query: str,
    *,
    top_n: int = 5,
    source: Optional[str] = None,
) -> list[dict[str, Any]]:
    data = _require_index()
    q_tokens = tokenize(query)
    if not q_tokens:
        return []
    q_lower = query.strip().lower()
    q_set = set(q_tokens)

    articles_map = _articles_by_key(data)
    raw_chunks = data.get("chunks") or []

    docs: list[tuple[dict[str, Any], str, list[str]]] = []
    for ch in raw_chunks:
        if not isinstance(ch, dict):
            continue
        url = str(ch.get("url") or "")
        text = str(ch.get("text") or "")
        if not url or not text:
            continue
        key = normalize_url(url)
        if source and infer_source(key) != source:
            continue
        title = str(ch.get("title") or "")
        toks = tokenize(f"{title}\n{text}")
        if toks:
            docs.append((ch, key, toks))

    if not docs:
        return []

    n_docs = len(docs)
    avg_len = sum(len(d[2]) for d in docs) / max(1, n_docs)
    df: dict[str, int] = {}
    for _, _, toks in docs:
        for t in q_set.intersection(toks):
            df[t] = df.get(t, 0) + 1

    k1, b = 1.2, 0.75
    best_by_page: dict[str, tuple[float, dict[str, Any]]] = {}

    for ch, key, toks in docs:
        tf: dict[str, int] = {}
        for t in toks:
            if t in q_set:
                tf[t] = tf.get(t, 0) + 1
        if not tf:
            continue
        dl = len(toks)
        score = 0.0
        for t in q_set:
            f = tf.get(t, 0)
            if f <= 0:
                continue
            n_t = df.get(t, 0)
            idf = math.log((n_docs - n_t + 0.5) / (n_t + 0.5) + 1.0)
            score += idf * (f * (k1 + 1.0)) / (f + k1 * (1.0 - b + b * dl / avg_len))

        heading_lower = str(ch.get("heading") or "").lower()
        if q_lower == heading_lower:
            score += 12.0
        elif q_lower and q_lower in heading_lower:
            score += 4.0

        art = articles_map.get(key)
        if art:
            t_en = str(art.get("titleEn") or "").strip().lower()
            t_zh = str(art.get("titleZh") or "").strip().lower()
            if q_lower and q_lower in (t_en, t_zh):
                score += 12.0

        prev = best_by_page.get(key)
        if prev is None or score > prev[0]:
            best_by_page[key] = (score, ch)

    ranked = sorted(best_by_page.items(), key=lambda kv: kv[1][0], reverse=True)
    results: list[dict[str, Any]] = []
    for key, (score, ch) in ranked[: max(1, top_n)]:
        art = articles_map.get(key) or {}
        url = str(art.get("url") or key)
        title_zh = str(art.get("titleZh") or "")
        title_en = str(art.get("titleEn") or "")
        if not title_zh and not title_en:
            title_zh = str(ch.get("title") or url)
        excerpt = (
            str(art.get("descriptionZh") or "")
            or str(art.get("descriptionEn") or "")
            or str(ch.get("text") or "")[:300]
        )
        results.append(
            {
                "score": round(score, 3),
                "url": url,
                "source": infer_source(url),
                "titleZh": title_zh,
                "titleEn": title_en,
                "tags": list(art.get("tags") or []),
                "date": str(art.get("date") or ""),
                "section": str(ch.get("title") or ""),
                "excerpt": excerpt,
            }
        )
    return results


def get_doc(name_or_url: str) -> dict[str, Any]:
    """Read full documentation for a command/article from the shared local index."""
    data = _require_index()
    articles_map = _articles_by_key(data)
    raw_chunks = data.get("chunks") or []

    needle = name_or_url.strip()
    needle_lower = needle.lower()
    norm = normalize_url(needle)

    matched_key: Optional[str] = None
    if norm in articles_map:
        matched_key = norm
    else:
        for key, art in articles_map.items():
            t_en = str(art.get("titleEn") or "").strip().lower()
            t_zh = str(art.get("titleZh") or "").strip().lower()
            slug = key.rsplit("/", 1)[-1].lower()
            if needle_lower in (t_en, t_zh, slug) or slug.endswith("_" + needle_lower):
                matched_key = key
                break

    if matched_key is None:
        # Also try exact heading match in chunks (for indexes built before articles[] existed)
        for ch in raw_chunks:
            if not isinstance(ch, dict):
                continue
            url = str(ch.get("url") or "")
            key = normalize_url(url)
            heading = str(ch.get("heading") or "").strip().lower()
            slug = key.rsplit("/", 1)[-1].lower()
            if needle_lower == heading or needle_lower == slug or slug.endswith("_" + needle_lower):
                matched_key = key
                break

    if matched_key is None:
        hits = search_kb(needle, top_n=1)
        if not hits:
            raise LookupError(f"No knowledge-base article found for: {name_or_url}")
        matched_key = normalize_url(hits[0]["url"])

    art = articles_map.get(matched_key) or {}
    body_parts: list[str] = []
    fallback_title = ""
    for ch in raw_chunks:
        if not isinstance(ch, dict):
            continue
        url = str(ch.get("url") or "")
        if normalize_url(url) != matched_key:
            continue
        if url.endswith("#meta"):
            continue
        if not fallback_title:
            fallback_title = str(ch.get("title") or "").split(" › ", 1)[0]
        text = str(ch.get("text") or "").strip()
        if text:
            body_parts.append(text)

    url = str(art.get("url") or matched_key)
    return {
        "url": url,
        "source": infer_source(url),
        "titleZh": str(art.get("titleZh") or fallback_title),
        "titleEn": str(art.get("titleEn") or ""),
        "keywordsZh": str(art.get("keywordsZh") or ""),
        "keywordsEn": str(art.get("keywordsEn") or ""),
        "tags": list(art.get("tags") or []),
        "date": str(art.get("date") or ""),
        "descriptionZh": str(art.get("descriptionZh") or ""),
        "descriptionEn": str(art.get("descriptionEn") or ""),
        "body": "\n\n".join(body_parts),
    }


def kb_status() -> dict[str, Any]:
    p = cache_path()
    data = load_index()
    pages = data.get("pages") if isinstance(data.get("pages"), list) else []
    articles = data.get("articles") if isinstance(data.get("articles"), list) else []
    chunks = data.get("chunks") if isinstance(data.get("chunks"), list) else []
    return {
        "cache_path": str(p),
        "exists": p.is_file(),
        "version": data.get("version"),
        "built_at": data.get("builtAt"),
        "checked_at": data.get("checkedAt"),
        "total_pages": len(pages),
        "total_articles": len(articles),
        "total_chunks": len(chunks),
        "gui_bridge_available": _gui_bridge_available(),
    }
