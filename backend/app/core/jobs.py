"""Reader jobs persisted to B2 under the account's phone UID (never a SQL id).

Layout, per job:
  reader_jobs/<uid>/<job>/state.json     status, items, progress
  reader_jobs/<uid>/<job>/input/<i>      the uploaded bytes of item i
  reader_jobs/<uid>/<job>/result/<i>.json the result of item i
  reader_jobs/<uid>/index.json           the account's recent jobs

Work runs in a background thread. Pages of one file scrape in a parallel worker pool.
After a restart the state says the job was running; it is reported as interrupted, and resume
re-reads the inputs from B2 and continues from the first unfinished item.
"""
from __future__ import annotations

import base64
import binascii
import gc
import io
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

MAX_ITEMS = 100
MAX_BYTES = 60 * 1024 * 1024
MAX_PAGES = 60
INDEX_KEEP = 20
WORKERS = 1
SAVE_EVERY = 2.0
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff")

_lock = threading.Lock()
_live: dict = {}


class _Cancelled(Exception):
    pass


class Store:
    def __init__(self, b2):
        self.b2 = b2

    def put_json(self, key, value):
        from app.services.upstash_queue import upstash_queue
        upstash_queue.set_json(key, value)
        if self.b2 and getattr(self.b2, "enabled", False):
            try:
                self.b2.put_json(key, value)
            except Exception:
                pass

    def get_json(self, key):
        from app.services.upstash_queue import upstash_queue
        hit = upstash_queue.get_json(key)
        if hit is not None:
            return hit
        if self.b2 and getattr(self.b2, "enabled", False):
            return self.b2.get_json(key)
        return None

    def put_bytes(self, key, data, content_type="application/octet-stream"):
        from app.services.upstash_queue import upstash_queue
        upstash_queue.set_json(key + ":b64", {"b64": base64.b64encode(data).decode("ascii")})
        if self.b2 and getattr(self.b2, "enabled", False):
            self.b2.put_bytes(key, data, content_type=content_type)

    def get_bytes(self, key):
        from app.services.upstash_queue import upstash_queue
        cached = upstash_queue.get_json(key + ":b64")
        if cached and cached.get("b64"):
            return base64.b64decode(cached["b64"])
        if self.b2 and getattr(self.b2, "enabled", False):
            return self.b2.get_bytes(key)
        return None


def _base(uid, job):
    return f"reader_jobs/{uid}/{job}"


def _index_key(uid):
    return f"reader_jobs/{uid}/index.json"


def _decode(data_url):
    head, _, body = (data_url or "").partition(",")
    if not head.startswith("data:") or not body:
        raise ValueError("A file could not be read")
    try:
        return base64.b64decode(body)
    except (binascii.Error, ValueError):
        raise ValueError("A file's data is damaged") from None


def _kind(name, ctype):
    n = (name or "").lower()
    c = (ctype or "").lower()
    if c.startswith("image/") or n.endswith(IMAGE_EXT):
        return "image"
    if c == "application/pdf" or n.endswith(".pdf"):
        return "pdf"
    if n.endswith(".docx"):
        return "docx"
    return "text"


def _units(kind, raw):
    """Yields (page, text, image). Text is set when a text layer exists; otherwise the page image is rendered."""
    if kind == "image":
        from PIL import Image
        with Image.open(io.BytesIO(raw)) as im:
            im.thumbnail((2400, 2400))
            yield 0, None, im.convert("RGB")
        return
    if kind == "pdf":
        from pypdf import PdfReader
        import pypdfium2 as pdfium
        reader = PdfReader(io.BytesIO(raw))
        pdf = pdfium.PdfDocument(raw)
        try:
            for i in range(min(len(reader.pages), MAX_PAGES)):
                txt = (reader.pages[i].extract_text() or "").strip()
                if txt:
                    yield i, txt, None
                else:
                    page = pdf[i]
                    bitmap = page.render(scale=1.5)
                    pil_img = bitmap.to_pil().convert("RGB")
                    bitmap.close()
                    page.close()
                    yield i, None, pil_img
        finally:
            pdf.close()
            gc.collect()
        return
    if kind == "docx":
        from app.core.ocr import _docx_text
        yield 0, _docx_text(raw), None
        return
    yield 0, raw.decode("utf-8", errors="replace"), None


def _save(store, uid, job, state):
    from app.services.upstash_queue import upstash_queue
    state["saved_at"] = time.time()
    key = _base(uid, job) + "/state.json"
    upstash_queue.set_json(key, state)
    store.put_json(key, state)


def _index_set(store, uid, job, created, items, status):
    idx = store.get_json(_index_key(uid)) or {"jobs": []}
    rows = [r for r in idx["jobs"] if r.get("id") != job]
    rows.insert(0, {"id": job, "created": created, "items": items, "status": status})
    store.put_json(_index_key(uid), {"jobs": rows[:INDEX_KEEP]})


def _run(store, uid, job, raw_inputs):
    from app.core.scrape import scrape_pil, text_result
    base = _base(uid, job)
    state = store.get_json(base + "/state.json")
    if not state:
        return
    with _lock:
        ctl = _live.setdefault(job, {"cancel": False, "thread": None})
    state["status"] = "running"
    _save(store, uid, job, state)
    pool = ThreadPoolExecutor(max_workers=WORKERS, thread_name_prefix="ruid-job")
    save_lock = threading.Lock()
    last = [time.time()]

    def progress():
        with save_lock:
            if time.time() - last[0] >= SAVE_EVERY:
                last[0] = time.time()
                _save(store, uid, job, state)

    try:
        for idx, item in enumerate(state["items"]):
            if ctl["cancel"]:
                break
            if item["status"] == "done":
                continue
            item.update({"status": "running", "pages_done": 0, "pages_total": 0, "error": ""})
            _save(store, uid, job, state)
            try:
                raw = raw_inputs[idx] if raw_inputs else store.get_bytes(f"{base}/input/{idx}")
                if raw is None:
                    raise RuntimeError("The input file is missing from storage")
                pages, batch = [], []

                def flush():
                    if not batch:
                        return
                    futs = [
                        (p, lang, pool.submit(scrape_pil, img, lang, "scrape", state.get("mode", "full")))
                        for p, lang, img in batch
                    ]
                    for p, lang, f in futs:
                        pages.append({"page": p, "lang": lang, **f.result()})
                        item["pages_done"] += 1
                        progress()
                    batch.clear()

                for page, text, img in _units(item["kind"], raw):
                    if ctl["cancel"]:
                        raise _Cancelled()
                    if text is not None:
                        pages.append({
                            "page": page,
                            "lang": "",
                            **text_result(text, item["name"], "pdf-text" if item["kind"] == "pdf" else item["kind"]),
                        })
                        item["pages_total"] += 1
                        item["pages_done"] += 1
                        progress()
                        continue
                    for lang in state["langs"]:
                        batch.append((page, lang, img))
                        item["pages_total"] += 1
                    if len(batch) >= WORKERS * 2:
                        flush()
                flush()
                pages.sort(key=lambda r: (r["page"], r.get("lang", "")))
                store.put_json(f"{base}/result/{idx}.json", {"kind": item["kind"], "pages": pages})
                item["status"] = "done"
            except _Cancelled:
                item["status"] = "cancelled"
                _save(store, uid, job, state)
                break
            except Exception as exc:
                item["status"] = "failed"
                item["error"] = str(exc)[:240]
                _save(store, uid, job, state)

        state["status"] = "cancelled" if ctl["cancel"] else "done"
        _save(store, uid, job, state)
        idx_doc = store.get_json(_index_key(uid)) or {"jobs": []}
        for r in idx_doc["jobs"]:
            if r.get("id") == job:
                r["status"] = state["status"]
        store.put_json(_index_key(uid), idx_doc)
    finally:
        pool.shutdown(wait=False)
        with _lock:
            _live.pop(job, None)


def _start(store, uid, job, raw_inputs):
    with _lock:
        cur = _live.get(job)
        if cur and cur["thread"] is not None and cur["thread"].is_alive():
            return
        _live[job] = {"cancel": False, "thread": None}
        t = threading.Thread(target=_run, args=(store, uid, job, raw_inputs), daemon=True)
        _live[job]["thread"] = t
        t.start()


def create(store, uid, items, langs, mode="full"):
    if not items:
        raise ValueError("No files to read")
    if len(items) > MAX_ITEMS:
        raise ValueError("A job holds at most 100 files")
    raws, total = [], 0
    for it in items:
        raw = _decode(it.get("data_url", ""))
        total += len(raw)
        if total > MAX_BYTES:
            raise ValueError("This batch is larger than 60 MB. Send it in smaller batches.")
        raws.append(raw)
    job = uuid.uuid4().hex
    base = _base(uid, job)
    for i, raw in enumerate(raws):
        store.put_bytes(
            f"{base}/input/{i}",
            raw,
            content_type=items[i].get("content_type") or "application/octet-stream",
        )
    created = time.time()
    langs = list(langs) or ["en"]
    state = {
        "id": job, "uid": uid, "status": "queued", "langs": langs, "created": created, "mode": mode,
        "items": [{
            "name": str(it.get("name") or "file")[:255],
            "ctype": str(it.get("content_type") or ""),
            "kind": _kind(it.get("name"), it.get("content_type")),
            "status": "queued",
            "pages_done": 0,
            "pages_total": 0,
            "error": "",
        } for it in items],
    }
    _save(store, uid, job, state)
    _index_set(store, uid, job, created, len(items), "queued")
    from app.services.upstash_queue import upstash_queue
    upstash_queue.enqueue("ruid:ocr:jobs", {"uid": uid, "job": job})
    _start(store, uid, job, raws)
    return job


def _owned(store, uid, job):
    from app.services.upstash_queue import upstash_queue
    key = _base(uid, job) + "/state.json"
    state = upstash_queue.get_json(key) or store.get_json(key)
    if not state or state.get("uid") != uid:
        return None
    return state


def snapshot(store, uid, job, have=frozenset()):
    state = _owned(store, uid, job)
    if state is None:
        return None
    with _lock:
        cur = _live.get(job)
        live = bool(cur and cur["thread"] is not None and cur["thread"].is_alive())
    status = state["status"]
    if status in ("running", "queued") and not live:
        status = "interrupted"
    items = []
    for idx, it in enumerate(state["items"]):
        entry = {k: it.get(k) for k in ("name", "kind", "status", "pages_done", "pages_total", "error")}
        if it["status"] == "done" and idx not in have:
            entry["result"] = store.get_json(f"{_base(uid, job)}/result/{idx}.json")
        items.append(entry)
    return {
        "id": job,
        "status": status,
        "items": items,
        "items_total": len(items),
        "items_done": sum(1 for i in items if i["status"] in ("done", "failed", "cancelled")),
        "pages_total": sum(i.get("pages_total") or 0 for i in items),
        "pages_done": sum(i.get("pages_done") or 0 for i in items),
    }


def item_result(store, uid, job, idx):
    if _owned(store, uid, job) is None:
        return None
    return store.get_json(f"{_base(uid, job)}/result/{idx}.json")


def cancel(store, uid, job):
    state = _owned(store, uid, job)
    if state is None:
        return False
    with _lock:
        cur = _live.get(job)
        if cur is not None:
            cur["cancel"] = True
            return True
    if state["status"] in ("interrupted", "running", "queued"):
        state["status"] = "cancelled"
        _save(store, uid, job, state)
    return True


def resume(store, uid, job):
    state = _owned(store, uid, job)
    if state is None:
        return False
    with _lock:
        cur = _live.get(job)
        if cur and cur["thread"] is not None and cur["thread"].is_alive():
            return True
    _start(store, uid, job, None)
    return True


def list_jobs(store, uid):
    return (store.get_json(_index_key(uid)) or {"jobs": []})["jobs"]
