# -*- coding: utf-8 -*-
"""NOMAD 信息助手核心：抓取 / 解析 / 去重 / 人设筛选 / 本地存档。
纯标准库实现，无需安装任何依赖。
"""
import os
import re
import json
import html
import math
import hashlib
import sqlite3
import time
import urllib.request
import urllib.parse
import urllib.error
import threading
import secrets
import tempfile

import recommender
import opportunities
from datetime import datetime
from email.utils import parsedate_to_datetime

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
SPACES = os.path.join(DATA, "spaces")
os.makedirs(DATA, exist_ok=True)
os.makedirs(SPACES, exist_ok=True)

# 每个请求线程绑定一个 space id；空 sid 表示主空间（数据仍在 data/ 根目录，向后兼容）
_ctx = threading.local()

def safe_sid(sid):
    """只保留安全字符，防止路径穿越。返回规范化后的 sid（空串=主空间）。"""
    if not sid:
        return ""
    sid = str(sid).strip()
    return sid if re.fullmatch(r"[A-Za-z0-9_-]{1,40}", sid) else ""

def set_space(sid):
    sid = safe_sid(sid)
    _ctx.sid = sid
    if sid:
        ensure_space(sid)
    return sid

def space_root():
    sid = getattr(_ctx, "sid", "")
    # owner = 主空间，直接映射到 data/ 根目录（承载原有数据）
    if not sid or sid == "owner":
        return DATA
    return os.path.join(SPACES, sid)

def _sp(name):
    return os.path.join(space_root(), name)

_SPACE_LOCK = threading.Lock()


def ensure_space(sid):
    # 首屏会并发读取统计、来源和列表，首次初始化只执行一次。
    if os.path.exists(_sp(".initialized")):
        return
    with _SPACE_LOCK:
        _init_space(sid)


def _init_space(sid):
    """首次访问某空间时初始化：默认人设/来源（各自独立），公开信息快照作为起步。"""
    sid = safe_sid(sid)
    if not sid or sid == "owner":
        return
    d = os.path.join(SPACES, sid)
    os.makedirs(d, exist_ok=True)
    marker = os.path.join(d, ".initialized")
    if os.path.exists(marker):
        return
    for filename, default in (("persona.json", DEFAULT_PERSONA), ("sources.json", DEFAULT_SOURCES)):
        path = os.path.join(d, filename)
        if not os.path.exists(path):
            save_json(path, default)
    if not any(os.path.exists(os.path.join(d, f)) for f in ("items.db", "items.json")):
        seed = seed_items_from_owner()
        if seed:
            save_items(seed)
    with open(marker, "w", encoding="utf-8") as f:
        f.write("1")


UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 " \
     "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"

DEFAULT_PERSONA = {
    "smart": True,
    "learn_opens": False,
    "goals": [],
    "school": "",  # 示例占位，请在「我的 · 人设」中改成你自己的学校/关注方向
    "major": "",
    "grade": "",
    "care": [],      # 关心的关键词
    "ignore": [],    # 不关心的关键词
    "min_score": 1,  # 推荐阈值
}

DEFAULT_SOURCES = [
    # —— GitHub（全部感兴趣，全收录）——
    {
        "id": "gh_trending", "name": "GitHub · 热门项目",
        "url": "https://github.com/trending", "pages": 1,
        "enabled": True, "parser": "gh_trending", "always_recommend": True,
    },
    {
        "id": "gh_blog", "name": "GitHub · 官方博客",
        "url": "https://github.blog/", "pages": 1,
        "enabled": True, "parser": "gh_blog", "always_recommend": True,
    },
    # —— 期刊 / 学术（全收录）——
    {
        "id": "arxiv_ai", "name": "arXiv · 人工智能论文",
        "url": "https://arxiv.org/list/cs.AI/recent", "pages": 1,
        "enabled": True, "parser": "arxiv", "always_recommend": True,
    },
    {
        "id": "arxiv_lg", "name": "arXiv · 机器学习论文",
        "url": "https://arxiv.org/list/cs.LG/recent", "pages": 1,
        "enabled": True, "parser": "arxiv", "always_recommend": True,
    },
    {
        "id": "ieee", "name": "IEEE Spectrum · 科技期刊",
        "url": "https://spectrum.ieee.org/", "pages": 1,
        "enabled": True, "parser": "ieee", "always_recommend": True,
    },
    {
        "id": "nature", "name": "Nature · 当期论文",
        "url": "https://www.nature.com/nature/current-issue/", "pages": 1,
        "enabled": True, "parser": "nature", "always_recommend": True,
    },
    # —— 教育部门（全收录）——
    {
        "id": "moe_notice", "name": "教育部 · 通知公告",
        "url": "http://www.moe.gov.cn/jyb_xwfb/s5147/", "pages": 1,
        "enabled": True, "parser": "moe", "always_recommend": True,
    },
    {
        "id": "moe_news", "name": "教育部 · 工作动态",
        "url": "http://www.moe.gov.cn/jyb_xwfb/gzdt_gzdt/", "pages": 1,
        "enabled": True, "parser": "moe", "always_recommend": True,
    },
    {
        "id": "shedu", "name": "上海市教委 · 最新动态",
        "url": "https://edu.sh.gov.cn/", "pages": 1,
        "enabled": True, "parser": "shedu", "always_recommend": True,
    },
]


# ---------- 基础读写 ----------
def load_json(path, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, obj):
    with tempfile.NamedTemporaryFile(mode="w", dir=os.path.dirname(path), encoding="utf-8",
                                     delete=False) as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    os.replace(f.name, path)


def get_persona():
    return load_json(_sp("persona.json"), DEFAULT_PERSONA)


def save_persona(p):
    p = dict(p)
    p["goals"] = opportunities.terms(p.get("goals"))
    for key in ("care", "ignore"):
        p[key] = _terms(p.get(key))
    save_json(_sp("persona.json"), p)
    return p


def get_sources():
    return load_json(_sp("sources.json"), DEFAULT_SOURCES)


def save_sources(s):
    save_json(_sp("sources.json"), s)
    return s


# ---------- SQLite 存储层（P1：JSON → SQLite）----------
# 每个空间一个 items.db；首次使用时把旧的 items.json 自动迁移进来。
_DB_READY = set()
_DB_LOCK = threading.Lock()

ITEM_FIELDS = (
    "id", "source_id", "source_name", "title", "date", "url", "summary",
    "content", "attachments", "first_seen", "fetched_at", "always_recommend",
    "starred", "user_note", "zh", "saved", "saved_at",
)


def _db_path():
    return _sp("items.db")


def _db():
    _ensure_db()
    conn = sqlite3.connect(_db_path(), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def _row_to_item(row):
    d = dict(row)
    # 兼容旧数据：缺失的新字段补默认值
    try:
        d["attachments"] = json.loads(d.get("attachments") or "[]")
    except Exception:
        d["attachments"] = []
    d.setdefault("content", "")
    d.setdefault("user_note", "")
    d.setdefault("zh", "")
    d.setdefault("saved_at", "")
    d["starred"] = bool(d.get("starred"))
    d["saved"] = bool(d.get("saved"))
    d["always_recommend"] = bool(d.get("always_recommend"))
    return d


def _upsert(conn, item, *, insert_only=False):
    """按 id 插入或替换一条；attachments 序列化为 JSON 文本。"""
    vals = []
    for f in ITEM_FIELDS:
        v = item.get(f, "")
        if f == "attachments":
            v = json.dumps(v or [], ensure_ascii=False)
        elif f in ("always_recommend", "starred", "saved"):
            v = 1 if item.get(f) else 0
        elif v is None:
            v = ""
        vals.append(v)
    cols = ",".join(ITEM_FIELDS)
    ph = ",".join("?" for _ in ITEM_FIELDS)
    operation = "IGNORE" if insert_only else "REPLACE"
    conn.execute("INSERT OR %s INTO items(%s) VALUES(%s)" % (operation, cols, ph), vals)


def _ensure_db():
    """建表 + 索引 + 从 items.json 迁移（幂等，线程安全）。"""
    p = _db_path()
    if p in _DB_READY:
        return
    with _DB_LOCK:
        if p in _DB_READY:
            return
        conn = sqlite3.connect(p, timeout=30)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA busy_timeout=30000")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS items(
                    id TEXT PRIMARY KEY,
                    source_id TEXT, source_name TEXT, title TEXT, date TEXT,
                    url TEXT, summary TEXT, content TEXT DEFAULT '',
                    attachments TEXT DEFAULT '[]', first_seen TEXT, fetched_at TEXT,
                    always_recommend INTEGER DEFAULT 0, starred INTEGER DEFAULT 0,
                    user_note TEXT DEFAULT '', zh TEXT DEFAULT '',
                    saved INTEGER DEFAULT 0, saved_at TEXT DEFAULT ''
                )
            """)
            # 按空间单独存放，避免更新文章、导出或初始化其他空间时复制阅读记录。
            conn.execute("""
                CREATE TABLE IF NOT EXISTS recommendation_feedback(
                    item_id TEXT PRIMARY KEY,
                    interest INTEGER NOT NULL DEFAULT 0 CHECK(interest IN (-1,0,1)),
                    opened INTEGER NOT NULL DEFAULT 0 CHECK(opened IN (0,1))
                )
            """)
            # 新字段兼容：老库若已存在但缺列，逐列补齐
            conn.execute("""
                CREATE TABLE IF NOT EXISTS opportunities(
                    item_id TEXT PRIMARY KEY,
                    tracked INTEGER NOT NULL DEFAULT 0 CHECK(tracked IN (0,1)),
                    done INTEGER NOT NULL DEFAULT 0 CHECK(done BETWEEN 0 AND 7)
                )
            """)
            have = {r[1] for r in conn.execute("PRAGMA table_info(items)")}
            for col, decl in (
                ("content", "TEXT DEFAULT ''"),
                ("starred", "INTEGER DEFAULT 0"),
                ("user_note", "TEXT DEFAULT ''"),
                ("zh", "TEXT DEFAULT ''"),
                ("saved", "INTEGER DEFAULT 0"),
                ("saved_at", "TEXT DEFAULT ''"),
            ):
                if col not in have:
                    conn.execute("ALTER TABLE items ADD COLUMN %s %s" % (col, decl))
            conn.execute("CREATE INDEX IF NOT EXISTS idx_items_date ON items(date DESC)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_items_source ON items(source_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_items_starred ON items(starred)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_items_saved ON items(saved)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_items_always ON items(always_recommend)")
            # 迁移：DB 为空且存在旧 items.json 时导入
            cnt = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
            jp = _sp("items.json")
            if cnt == 0 and os.path.exists(jp):
                legacy = load_json(jp, [])
                for it in legacy:
                    _upsert(conn, it)
            conn.commit()
        finally:
            conn.close()
        _DB_READY.add(p)


def get_items(include_content=False):
    """读取全部条目。默认不取正文（列表场景省带宽），需要正文时 include_content=True。"""
    conn = _db()
    try:
        cols = ",".join(ITEM_FIELDS) if include_content else \
            ",".join(f for f in ITEM_FIELDS if f != "content")
        rows = conn.execute("SELECT %s FROM items" % cols).fetchall()
        out = [_row_to_item(r) for r in rows]
        out.sort(key=lambda x: (x.get("date") or ""), reverse=True)
        return out
    finally:
        conn.close()


def save_items(items):
    """全量 UPSERT（按 id 幂等），不删除已有条目，避免抓取失败时丢数据。"""
    conn = _db()
    try:
        with conn:
            for it in items:
                _upsert(conn, it)
    finally:
        conn.close()


def seed_items_from_owner():
    """只复制公开来源，排除主空间的手记、私有来源、收藏、入库、翻译和批注。"""
    public_ids = {s["id"] for s in DEFAULT_SOURCES}
    fields = ("id", "source_id", "source_name", "title", "date", "url", "summary",
              "attachments", "first_seen", "fetched_at", "always_recommend")
    return [{k: it[k] for k in fields if k in it}
            for it in _owner_snapshot() if it.get("source_id") in public_ids]


def _owner_snapshot():
    """初始化新空间：复制主空间条目作为起步内容（直接读 DATA，不受当前 sid 影响）。"""
    p = os.path.join(DATA, "items.db")
    if os.path.exists(p):
        try:
            conn = sqlite3.connect(p, timeout=30)
            conn.row_factory = sqlite3.Row
            try:
                # SELECT * 兼容尚未迁移新列的旧库，缺失字段由 _row_to_item 补默认值
                return [_row_to_item(r) for r in conn.execute("SELECT * FROM items")]
            finally:
                conn.close()
        except Exception:
            pass
    return load_json(os.path.join(DATA, "items.json"), [])


def update_item_field(item_id, updates):
    """字段级更新（收藏 / 存入数据库 / 批注 / 中文翻译 / 正文）。只接受白名单字段。"""
    allowed = {"starred", "user_note", "zh", "content", "saved"}
    pairs = [(k, v) for k, v in (updates or {}).items() if k in allowed]
    if not pairs:
        return {"ok": False, "error": "no valid field"}
    conn = _db()
    try:
        sets, vals = [], []
        for k, v in pairs:
            if k in ("starred", "saved"):
                v = 1 if v else 0
            sets.append("%s=?" % k)
            vals.append(v)
            # 存入数据库时记下时间，移出时清空，便于列表展示
            if k == "saved":
                sets.append("saved_at=?")
                vals.append(datetime.now().strftime("%Y-%m-%d %H:%M:%S") if v else "")
        vals.append(item_id)
        with conn:
            if not conn.execute("UPDATE items SET %s WHERE id=?" % ",".join(sets), vals).rowcount:
                return {"ok": False, "error": "条目已不存在"}
        return {"ok": True}
    finally:
        conn.close()


def get_item(item_id):
    """取单条完整内容（含正文/批注/翻译），供前端展开详情。"""
    conn = _db()
    try:
        row = conn.execute("SELECT %s FROM items WHERE id=?" % ",".join(ITEM_FIELDS),
                           (item_id,)).fetchone()
        return _row_to_item(row) if row else None
    finally:
        conn.close()


# ---------- 手动存储的信息 ----------
def add_note(title, content="", source_name="我的记录", date="", url=""):
    """手动新增一条信息，存进 items 表。
    用 source_id='manual' 标记；默认全收录，保证它出现在推荐视图、不被关键词筛选掉。
    正文存 content，摘要取正文开头，因此全文/语义搜索、收藏、批注、导出全部自动可用。"""
    title = (title or "").strip()
    content = (content or "").strip()
    if not title and not content:
        return {"ok": False, "error": "empty"}
    now = datetime.now()
    item = {
        "id": "manual_" + secrets.token_hex(8),
        "source_id": "manual",
        "source_name": (source_name or "我的记录").strip()[:60],
        "title": title or content[:60],
        "date": (date or "").strip() or now.strftime("%Y-%m-%d"),
        "url": (url or "").strip(),
        "summary": content[:400],
        "content": content,
        "attachments": [],
        "first_seen": now.strftime("%Y-%m-%d %H:%M:%S"),
        "fetched_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "always_recommend": 1,
        "starred": 0,
        "user_note": "",
        "zh": "",
    }
    conn = _db()
    try:
        with conn:
            _upsert(conn, item)
        return {"ok": True, "item": get_item(item["id"])}
    finally:
        conn.close()


def update_note(item_id, title, content, source_name=None, date=None):
    """编辑手动条目（仅允许 source_id='manual'），同步更新 title/summary/content。"""
    conn = _db()
    try:
        row = conn.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
        if not row or row["source_id"] != "manual":
            return {"ok": False, "error": "not a manual note"}
        title = (title or "").strip()
        content = (content or "").strip()
        if not title and not content:
            return {"ok": False, "error": "请填写标题或正文"}
        with conn:
            conn.execute(
                "UPDATE items SET title=?, summary=?, content=?, source_name=?, date=?, zh='' WHERE id=?",
                (title or content[:60], content[:400], content,
                 row["source_name"] if source_name is None else (source_name.strip()[:60] or "我的记录"),
                 row["date"] if date is None else (date.strip() or datetime.now().strftime("%Y-%m-%d")), item_id))
        return {"ok": True}
    finally:
        conn.close()


def delete_note(item_id):
    """删除手动条目（仅允许 source_id='manual'）。"""
    conn = _db()
    try:
        row = conn.execute("SELECT source_id FROM items WHERE id=?", (item_id,)).fetchone()
        if not row or row["source_id"] != "manual":
            return {"ok": False, "error": "not a manual note"}
        with conn:
            conn.execute("DELETE FROM items WHERE id=?", (item_id,))
        return {"ok": True}
    finally:
        conn.close()


def save_to_library(title, url="", snippet="", source_name="联网搜索", date="", content=""):
    """把任意来源的信息（含联网搜索结果）存入「我的数据库」。
    用 URL 生成稳定 id：重复保存只更新保存时间，不重复入库、不覆盖已有正文和批注。"""
    title = (title or "").strip()
    url = (url or "").strip()
    snippet = (snippet or "").strip()
    content = (content or "").strip() or snippet
    if not title and not url and not content:
        return {"ok": False, "error": "empty"}
    iid = ("web_" + hashlib.md5(url.encode("utf-8")).hexdigest()[:16]) if url \
        else ("web_" + secrets.token_hex(8))
    now = datetime.now()
    stamps = now.strftime("%Y-%m-%d %H:%M:%S")
    conn = _db()
    already = False
    try:
        row = conn.execute("SELECT id FROM items WHERE id=?", (iid,)).fetchone()
        with conn:
            if row:
                already = True
                conn.execute("UPDATE items SET saved=1, saved_at=? WHERE id=?", (stamps, iid))
            else:
                item = {
                    "id": iid,
                    "source_id": "saved_web",
                    "source_name": (source_name or "联网搜索").strip()[:60],
                    "title": title or (url[:80] if url else content[:60]),
                    "date": (date or "").strip() or now.strftime("%Y-%m-%d"),
                    "url": url,
                    "summary": (snippet or content)[:400],
                    "content": content,
                    "attachments": [],
                    "first_seen": stamps,
                    "fetched_at": stamps,
                    "always_recommend": 1,
                    "starred": 0,
                    "user_note": "",
                    "zh": "",
                    "saved": 1,
                    "saved_at": stamps,
                }
                _upsert(conn, item)
    finally:
        conn.close()
    return {"ok": True, "already": already, "item": get_item(iid)}


def get_zh_map():
    """读取服务端保存的全部中文翻译 {id: text}。"""
    conn = _db()
    try:
        rows = conn.execute("SELECT id, zh FROM items WHERE zh!='' AND zh IS NOT NULL").fetchall()
        return {r["id"]: r["zh"] for r in rows}
    finally:
        conn.close()


def save_zh_map(zh_map):
    """批量保存中文翻译（前端把整张表回写，服务端按 id 更新）。"""
    n = 0
    conn = _db()
    try:
        with conn:
            for iid, text in (zh_map or {}).items():
                if not text:
                    continue
                cur = conn.execute("UPDATE items SET zh=? WHERE id=?", (text, iid))
                n += cur.rowcount
        return {"ok": True, "updated": n}
    finally:
        conn.close()


def get_ask_results():
    """读取 AI 写回的智能问询结果（最新在前）。"""
    return load_json(_sp("ask_results.json"), [])


def add_ask_result(question, answer="", results=None, source_note=""):
    """新增一条智能问询结果。供 AI 助手把联网检索结果写回本地供界面展示。"""
    data = get_ask_results()
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    entry = {
        "id": hashlib.sha1((question + now).encode("utf-8")).hexdigest()[:12],
        "question": question,
        "answer": answer,
        "results": results or [],
        "source_note": source_note,
        "created_at": now,
    }
    data.insert(0, entry)
    save_json(_sp("ask_results.json"), data[:50])  # 最多保留 50 条
    return entry


ASK_KEY_PATH = os.path.join(DATA, "ask_key.txt")


def get_or_create_ask_key():
    """云端写入密钥：只有持密钥的人能写问询结果，防止公开服务被任意篡改。"""
    if os.path.exists(ASK_KEY_PATH):
        with open(ASK_KEY_PATH, "r", encoding="utf-8") as f:
            return f.read().strip()
    key = secrets.token_hex(16)
    with open(ASK_KEY_PATH, "w", encoding="utf-8") as f:
        f.write(key)
    return key


def check_ask_key(given):
    import hmac
    return bool(given) and hmac.compare_digest(str(given), get_or_create_ask_key())


def remove_ask_result(rid):
    data = [x for x in get_ask_results() if x.get("id") != rid]
    save_json(_sp("ask_results.json"), data)
    return {"ok": True}


# ---------- 网络抓取 ----------
def fetch_url(url, timeout=15, retries=2):
    """抓取网页文本：超时重试 + 递增退避；编码按 utf-8 → gb18030 → gbk 尝试。"""
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("仅支持 HTTP 和 HTTPS 网址")
    headers = {
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
            text = None
            for enc in ("utf-8", "gb18030", "gbk"):
                try:
                    text = raw.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue
            return text if text is not None else raw.decode("utf-8", "ignore")
        except Exception as e:
            last = e
            if attempt < retries:
                time.sleep(0.8 * (attempt + 1))
    raise last


# ---------- 来源管理 ----------
def test_source(url, pages=1):
    """试抓预览：不写入存档，只返回能抓到的条目，供确认后再添加。"""
    source = {"id": "test", "name": "试抓预览", "url": url, "pages": pages}
    found = []
    seen_url = set()
    cur = url
    for _ in range(max(1, int(pages))):
        if not cur or cur in seen_url:
            break
        seen_url.add(cur)
        try:
            page = fetch_url(cur)
        except Exception as e:
            return {"ok": False, "error": repr(e), "items": found}
        items, nxt = parse_list_page(page, cur, source)
        found.extend(items)
        cur = nxt
    # 去重
    uniq = {}
    for it in found:
        uniq.setdefault(it["id"], it)
    result = list(uniq.values())
    return {"ok": True, "count": len(result), "items": result[:20]}


def add_source(name, url, pages=1):
    sources = get_sources()
    sid = "src_" + hashlib.sha1((url or "").encode("utf-8")).hexdigest()[:10]
    for s in sources:
        if s.get("url") == url:
            return {"ok": False, "error": "该来源已存在", "sources": sources}
    sources.append({
        "id": sid, "name": name or url, "url": url,
        "pages": max(1, int(pages)), "enabled": True,
    })
    save_sources(sources)
    return {"ok": True, "sources": sources}


def remove_source(sid):
    sources = [s for s in get_sources() if s.get("id") != sid]
    save_sources(sources)
    return {"ok": True, "sources": sources}


# ---------- 解析列表页 ----------
LINK_RE = re.compile(
    r'<a[^>]*href="([^"]+)"[^>]*title="([^"]+)"[^>]*>.*?</a>\s*<time[^>]*>\s*([0-9\-]+)\s*</time>',
    re.S | re.I,
)
# 兼容 标题在标签文本内、日期在前一圈的情况
LINK_RE2 = re.compile(
    r'<a[^>]*href="([^"]+)"[^>]*title="([^"]+)"[^>]*>.*?</a>', re.S | re.I
)
NEXT_RE = re.compile(r'<a[^>]*href="([^"]+)"[^>]*>\s*下页\s*</a>', re.I)
NEXT_RE_EN = re.compile(r'<a[^>]*href="([^"]+)"[^>]*>\s*(?:下一页|next|&gt;&gt;|»)\s*</a>', re.I)

# 通用解析用：抓取所有链接
A_TAG_RE = re.compile(r'<a\b([^>]*)>(.*?)</a>', re.S | re.I)
HREF_RE = re.compile(r'href="([^"]+)"', re.I)
TITLE_ATTR_RE = re.compile(r'title="([^"]+)"', re.I)
DATE_RE = re.compile(r'(20[0-9]{2})[-/年.]?\s*([01]?[0-9])[-/月.]?\s*([0-3]?[0-9])')
SKIP_TITLES = {"首页", "通知公告", "更多", "进入新闻网", "登录", "注册", "返回",
               "Home", "Next", "首页", "详情", "阅读全文", "English", "中文"}


def strip_tags(s):
    s = re.sub(r"<script.*?</script>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<style.*?</style>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def parse_generic(page_html, page_url, source):
    """通用网页解析：从任意链接页里提取「标题 + 链接 + 日期」。
    不依赖特定网站结构，作为专用解析失败时的兜底。"""
    items = []
    seen = set()
    for m in A_TAG_RE.finditer(page_html):
        attrs, inner = m.group(1), m.group(2)
        hm = HREF_RE.search(attrs)
        if not hm:
            continue
        href = hm.group(1)
        if href.startswith(("javascript:", "#", "mailto:", "tel:")):
            continue
        tm = TITLE_ATTR_RE.search(attrs)
        title = html.unescape(tm.group(1)).strip() if tm else ""
        if not title:
            title = strip_tags(inner).strip()
        if len(title) < 8 or title in SKIP_TITLES:
            continue
        # 在链接节点前后一小段里找日期
        ctx = page_html[max(0, m.start() - 120): m.end() + 160]
        dm = DATE_RE.search(ctx)
        date = ""
        if dm:
            y, mo, d = dm.group(1), int(dm.group(2)), int(dm.group(3))
            if 1 <= mo <= 12 and 1 <= d <= 31:
                date = "%s-%02d-%02d" % (y, mo, d)
        full = urllib.parse.urljoin(page_url, href)
        key = hashlib.sha1(full.encode("utf-8")).hexdigest()
        if key in seen:
            continue
        seen.add(key)
        items.append({
            "id": key, "source_id": source["id"], "source_name": source["name"],
            "title": title[:120], "date": date, "url": full,
            "summary": "", "attachments": [],
        })
        if len(items) >= 60:
            break
    nxt = NEXT_RE.search(page_html) or NEXT_RE_EN.search(page_html)
    next_url = urllib.parse.urljoin(page_url, nxt.group(1)) if nxt else None
    return items, next_url


# ---------- 专用解析器：期刊 / GitHub / 教育部门 ----------
def _mk_item(source, full_url, title, date="", summary=""):
    key = hashlib.sha1(full_url.encode("utf-8")).hexdigest()
    return {
        "id": key, "source_id": source["id"], "source_name": source["name"],
        "title": (title or "")[:160], "date": date, "url": full_url,
        "summary": (summary or "")[:400], "attachments": [],
    }


def parse_arxiv(page_html, page_url, source):
    """arXiv 最新论文列表：/abs/ID 为链接，list-title 为标题，abstract 为摘要。"""
    items = []
    # 按 <dt>...<dd> 逐条切分
    blocks = re.findall(r"<dt\b.*?</dt>\s*<dd\b.*?</dd>", page_html, re.S | re.I)
    for b in blocks:
        hm = re.search(r'href\s*=\s*["\']?(/abs/[0-9.]+)', b, re.I)
        if not hm:
            continue
        tm = re.search(r"list-title[^>]*>.*?</span>\s*(.*?)</div>", b, re.S | re.I)
        title = html.unescape(strip_tags(tm.group(1))).strip() if tm else ""
        if not title:
            continue
        am = re.search(r'<p class="[^"]*mathjax[^"]*"[^>]*>(.*?)</p>', b, re.S | re.I)
        abstract = html.unescape(strip_tags(am.group(1))).strip() if am else ""
        full = urllib.parse.urljoin(page_url, hm.group(1))
        items.append(_mk_item(source, full, title, summary=abstract))
    # 从 <h3> 里取日期作为这几批论文的发布日期（Fri, 11 Dec 2026）
    MONTHS = {m: i for i, m in enumerate(
        ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
         "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}
    dm = re.findall(r"<h3[^>]*>\s*[A-Z][a-z]{2},\s*(\d{1,2})\s+([A-Z][a-z]{2})\s+(20\d\d)", page_html)
    if dm and items:
        day, mon, year = dm[0]
        date_str = "%s-%02d-%02d" % (year, MONTHS.get(mon, 1), int(day))
        for it in items:
            it["date"] = date_str
    return items, None


def parse_gh_trending(page_html, page_url, source):
    """GitHub Trending：article.Box-row → 仓库 owner/repo + 简介。"""
    items = []
    for block in re.findall(r'<article class="Box-row">.*?</article>', page_html, re.S | re.I):
        hm = re.search(r'<h2[^>]*>\s*<a[^>]*href="(/[^"]+)"[^>]*>(.*?)</a>', block, re.S | re.I)
        if not hm:
            continue
        raw = hm.group(2)
        # 仓库名：优先 text-normal 里的 owner，拼接后面的 repo 文本
        owner = re.search(r'class="text-normal"[^>]*>\s*([^<]+?)\s*/', raw, re.S)
        name_txt = html.unescape(strip_tags(raw)).strip().replace("\n", " ")
        name_txt = re.sub(r"\s+", " ", name_txt)
        repo = name_txt.split()[-1] if name_txt else ""
        title = ""
        if owner:
            title = (owner.group(1).strip() + "/" + repo).strip()
        else:
            title = repo
        title = title.replace(" /", "/").replace("/ ", "/")
        dm = re.search(r'<p class="col-9[^"]*"[^>]*>(.*?)</p>', block, re.S | re.I)
        desc = html.unescape(strip_tags(dm.group(1))).strip() if dm else ""
        full = urllib.parse.urljoin(page_url, hm.group(1))
        items.append(_mk_item(source, full, title or repo, summary=desc))
    return items, None


def parse_gh_blog(page_html, page_url, source):
    """GitHub Blog：文章中各类链接（含分类路径）+ 标题文本 + <time datetime>。"""
    items = []
    seen = set()
    prefixes = ("/security/", "/news-insights/", "/ai-and-ml/", "/developer-skills/",
                "/company-news/", "/opensource/", "/changelog/", "/software-dev/")
    for m in re.finditer(r'<a[^>]*class="[^"]*titleLink[^"]*"[^>]*href="(/[^"?#]+)"[^>]*>(.*?)</a>', page_html, re.S | re.I):
        href = m.group(1)
        if not href.startswith(prefixes):
            continue
        title = html.unescape(strip_tags(m.group(2))).strip()
        if not title:
            continue
        full = urllib.parse.urljoin(page_url, href)
        if full in seen:
            continue
        seen.add(full)
        # 在链接后一段里找 datetime
        seg = page_html[m.end(): m.end() + 1800]
        dm = re.search(r'datetime="([0-9]{4}-[0-9]{2}-[0-9]{2})', seg)
        date = dm.group(1) if dm else ""
        pm = re.search(r'class="[^"]*dek[^"]*"[^>]*>(.*?)</p>', seg, re.S | re.I)
        desc = html.unescape(strip_tags(pm.group(1))).strip() if pm else ""
        items.append(_mk_item(source, full, title, date=date, summary=desc))
    return items, None


def parse_moe(page_html, page_url, source):
    """教育部：href 内 tYYYYMMDD 提供日期，title 属性为标题。"""
    items = []
    seen = set()
    for m in re.finditer(r'<a[^>]+href="([^"]+)"[^>]*title="([^"]{6,})"[^>]*>.*?</a>', page_html, re.S | re.I):
        href, title = m.group(1), html.unescape(m.group(2)).strip()
        dm = re.search(r"/t(20\d{2})(\d{2})(\d{2})_", href)
        if not dm:
            continue
        full = urllib.parse.urljoin(page_url, href)
        if full in seen:
            continue
        seen.add(full)
        date = "%s-%s-%s" % (dm.group(1), dm.group(2), dm.group(3))
        items.append(_mk_item(source, full, title, date=date))
    return items, None


def parse_shedu(page_html, page_url, source):
    """上海市教委：href 内 /YYYYMMDD/ 提供日期，过滤掉轮播图 alt 文案。"""
    items = []
    seen = set()
    for m in re.finditer(r'<a[^>]+href="([^"]+)"[^>]*title="([^"]{6,})"[^>]*>.*?</a>', page_html, re.S | re.I):
        href, title = m.group(1), html.unescape(m.group(2)).strip()
        dm = re.search(r"/(20\d{2})(\d{2})(\d{2})/", href)
        if not dm:
            continue
        if title.startswith("共") and "图片" in title:
            continue
        full = urllib.parse.urljoin(page_url, href)
        if full in seen:
            continue
        seen.add(full)
        date = "%s-%s-%s" % (dm.group(1), dm.group(2), dm.group(3))
        items.append(_mk_item(source, full, title, date=date))
    return items, None


def parse_ieee(page_html, page_url, source):
    """IEEE Spectrum：只取文章链接（排除 topic/type/feed 等栏目页）。"""
    items = []
    seen = set()
    bad = ("topic/", "type/", "customfeeds", "ppid-info", "privacy", "newsletter", "/topic")
    for m in re.finditer(r'<a[^>]+href="(https://spectrum\.ieee\.org/[^"?#]+)"[^>]*>(.*?)</a>', page_html, re.S | re.I):
        href = m.group(1)
        title = html.unescape(strip_tags(m.group(2))).strip()
        if len(title) < 12 or any(b in href for b in bad):
            continue
        if href in seen:
            continue
        seen.add(href)
        items.append(_mk_item(source, href, title))
        if len(items) >= 40:
            break
    return items, None


def parse_nature(page_html, page_url, source):
    """Nature 当前期：文章链接 /articles/ 或 /research/，标题取链接文本。"""
    items = []
    seen = set()
    for m in re.finditer(r'<a[^>]+href="(/articles/[^"?#]+)"[^>]*>(.*?)</a>', page_html, re.S | re.I):
        href = m.group(1)
        title = html.unescape(strip_tags(m.group(2))).strip()
        if len(title) < 12:
            continue
        full = urllib.parse.urljoin(page_url, href)
        if full in seen:
            continue
        seen.add(full)
        items.append(_mk_item(source, full, title))
        if len(items) >= 40:
            break
    return items, None


SPECIAL_PARSERS = {
    "arxiv": parse_arxiv,
    "gh_trending": parse_gh_trending,
    "gh_blog": parse_gh_blog,
    "moe": parse_moe,
    "shedu": parse_shedu,
    "ieee": parse_ieee,
    "nature": parse_nature,
}


def _looks_like_feed(text):
    """粗判是否为 RSS/Atom XML。"""
    head = (text or "").lstrip()[:400].lower()
    return ("<?xml" in head and ("<rss" in head or "<feed" in head)) or \
        head.startswith("<rss") or head.startswith("<feed")


def parse_feed(page_html, page_url, source):
    """RSS/Atom 解析（标准库 ElementTree），返回 (items, None)。"""
    import xml.etree.ElementTree as ET
    items = []
    root = ET.fromstring(page_html.encode("utf-8") if isinstance(page_html, str) else page_html)
    tag = root.tag.lower()
    if tag.endswith("rss") or (root.find("channel") is not None):
        channel = root.find("channel")
        if channel is None:
            channel = root
        nodes = channel.findall("item")
    else:  # Atom
        ns = "{http://www.w3.org/2005/Atom}"
        nodes = root.findall(ns + "entry")
        if not nodes:
            nodes = [n for n in root.iter() if n.tag.lower().endswith("entry")]
    seen = set()
    for n in nodes:
        def txt(name):
            el = n.find(name)
            if el is None:
                # Atom 带命名空间
                el = next((c for c in n if c.tag.rsplit("}", 1)[-1].lower() == name.lower()), None)
            return html.unescape((el.text or "").strip()) if el is not None else ""

        title = txt("title")
        link = txt("link")
        if not link:
            le = next((c for c in list(n) if c.tag.lower().endswith("link")), None)
            if le is not None:
                link = le.attrib.get("href", "")
        date = txt("pubDate") or txt("published") or txt("updated") or txt("date")
        desc = txt("description") or txt("summary") or txt("content")
        if not title or not link:
            continue
        full = urllib.parse.urljoin(page_url, link)
        if full in seen:
            continue
        seen.add(full)
        norm_date = ""
        if date:
            # 先读 RSS 邮件日期，避免把年份后面的小时数误认成月日。
            try:
                norm_date = parsedate_to_datetime(date).date().isoformat()
            except (ValueError, TypeError, OverflowError):
                dm = DATE_RE.search(date)
                if dm:
                    try:
                        norm_date = datetime(*map(int, dm.groups())).date().isoformat()
                    except ValueError:
                        pass
        it = _mk_item(source, full, title, date=norm_date, summary=strip_tags(desc)[:400])
        items.append(it)
    return items, None


def parse_list_page(page_html, page_url, source):
    # RSS/Atom 优先：网站提供结构化 feed 时最稳定，不受改版影响
    if _looks_like_feed(page_html):
        try:
            items, nxt = parse_feed(page_html, page_url, source)
            if items:
                return items, nxt
        except Exception:
            pass
    # 专用解析器优先
    parser = SPECIAL_PARSERS.get(source.get("parser", ""))
    if parser:
        try:
            items, next_url = parser(page_html, page_url, source)
            if items:
                return items, next_url
        except Exception:
            pass  # 专用解析失败则回退通用解析
    items = []
    seen = set()
    for m in LINK_RE.finditer(page_html):
        href, title, date = m.group(1), html.unescape(m.group(2)).strip(), m.group(3).strip()
        if len(title) < 6 or title in ("首页", "通知公告", "更多", "进入新闻网"):
            continue
        full = urllib.parse.urljoin(page_url, href)
        key = hashlib.sha1(full.encode("utf-8")).hexdigest()
        if key in seen:
            continue
        seen.add(key)
        items.append({
            "id": key,
            "source_id": source["id"],
            "source_name": source["name"],
            "title": title,
            "date": date,
            "url": full,
            "summary": "",
            "attachments": [],
        })
    # 兜底：专用结构没匹配到，用通用解析（适配任意网站）
    if not items:
        return parse_generic(page_html, page_url, source)
    nxt = NEXT_RE.search(page_html) or NEXT_RE_EN.search(page_html)
    next_url = urllib.parse.urljoin(page_url, nxt.group(1)) if nxt else None
    return items, next_url


def enrich_arxiv(item):
    """从 arXiv 详情页 /abs/ID 抓论文摘要（abstract）。"""
    try:
        page = fetch_url(item["url"], timeout=12)
        m = re.search(r'<blockquote class="abstract[^>]*>(.*?)</blockquote>', page, re.S | re.I)
        if m:
            txt = strip_tags(m.group(1))
            txt = re.sub(r"^Abstract:\s*", "", txt, flags=re.I)
            item["summary"] = txt.strip()[:400]
            item["content"] = txt.strip()[:20000]
    except Exception:
        pass
    return item


def enrich_detail(item):
    """抓详情页：保存正文全文（本地存档，断网可读）+ 摘要 + 附件链接。"""
    try:
        page = fetch_url(item["url"], timeout=12)
    except Exception as e:
        item["summary"] = "（详情抓取失败：%s）" % repr(e)
        return item
    txt = strip_tags(page)
    # 正文全文存档：最多 2 万字符，足够离线阅读且控制 DB 体积
    item["content"] = txt[:20000]
    # 摘要取正文开头若干词
    words = txt.split(" ")
    item["summary"] = " ".join(words[:180])[:400]
    links = re.findall(r'href="([^"]+\.(?:pdf|doc|docx|xls|xlsx|zip))"', page, re.I)
    item["attachments"] = [urllib.parse.urljoin(item["url"], l) for l in links[:10]]
    return item


# ---------- 人设筛选 ----------
def _terms(text):
    """把中文关键词串按常见分隔符切开。"""
    if isinstance(text, (list, tuple)):
        text = ",".join(map(str, text))
    parts = re.split(r"[,，;；、\s/|]+", str(text or ""))
    return list(dict.fromkeys(p.strip() for p in parts if p.strip()))


def _feedback():
    conn = _db()
    try:
        return {row["item_id"]: (row["interest"], bool(row["opened"]))
                for row in conn.execute("SELECT * FROM recommendation_feedback")}
    finally:
        conn.close()


def record_feedback(item_id, action):
    """喜欢和不感兴趣互斥。打开只记一个标志，不保留次数和时间。"""
    choices = {"like": 1, "dislike": -1, "neutral": 0}
    if not isinstance(action, str) or action not in (*choices, "open"):
        return {"ok": False, "error": "操作无效"}
    if action == "open":
        settings = get_persona()
        if not settings.get("smart", True) or not settings.get("learn_opens"):
            return {"ok": True, "recorded": False}
    conn = _db()
    try:
        with conn:
            row = conn.execute("SELECT source_id FROM items WHERE id=?", (item_id,)).fetchone()
            if not row or row["source_id"] == "manual":
                return {"ok": False, "error": "该条目不参与推荐学习"}
            conn.execute("INSERT OR IGNORE INTO recommendation_feedback(item_id) VALUES (?)", (item_id,))
            if action == "open":
                conn.execute("UPDATE recommendation_feedback SET opened=1 WHERE item_id=?", (item_id,))
            else:
                conn.execute("UPDATE recommendation_feedback SET interest=? WHERE item_id=?",
                             (choices[action], item_id))
                conn.execute("DELETE FROM recommendation_feedback WHERE item_id=? AND opened=0 AND interest=0",
                             (item_id,))
        return {"ok": True, "recorded": True}
    finally:
        conn.close()


def clear_feedback():
    conn = _db()
    try:
        with conn:
            conn.execute("DELETE FROM recommendation_feedback")
        return {"ok": True}
    finally:
        conn.close()


def classify(item, persona, feedback=None):
    title = item.get("title", "")
    summary = item.get("summary", "")
    hay = (title + " " + summary + " " + (item.get("zh") or "")).casefold()
    care = _terms(persona.get("care", ""))
    ignore = _terms(persona.get("ignore", ""))
    hit_care = [k for k in care if k.casefold() in hay]
    hit_ignore = [k for k in ignore if k.casefold() in hay]
    score = len(hit_care) - len(hit_ignore)
    try:
        threshold = int(persona.get("min_score", 1))
    except Exception:
        threshold = 1
    recommended = score >= (0 if persona.get("strict") and ignore and not care else threshold)
    reasons = []
    # 标记为「全收录」的来源（GitHub / 期刊 / 教育部门等），用户明确表示全部感兴趣，
    # 不受校园关键词筛选影响，直接推荐。
    strict = persona.get("strict") and (care or ignore)
    personal = item.get("source_id") in ("manual", "saved_web")
    if item.get("always_recommend") and (not strict or personal):
        recommended = True
        reasons.append("全收录来源：" + item.get("source_name", ""))
    if hit_care:
        reasons.append("关心：" + "、".join(hit_care))
    if hit_ignore:
        reasons.append("排除：" + "、".join(hit_ignore))
    if not reasons:
        reasons.append("无关键词命中")
    d = dict(item)
    interest, opened = (feedback or {}).get(d.get("id"), (0, False))
    d["interest"] = interest
    d["opened"] = opened
    d["matched"] = hit_care
    d["score"] = score
    d["recommended"] = recommended and interest != -1
    d["reason"] = " / ".join(reasons)
    return d


# ---------- 抓取流程 ----------
def _fetch_source(src, max_pages=None):
    """抓单个来源的列表页（含分页），只做网络+解析，不碰空间文件，可安全并发。
    返回 (src, items, errors)；errors 记录每一页失败原因，供界面展示。"""
    out = []
    errors = []
    url = src.get("url", "")
    pages = max_pages if max_pages else int(src.get("pages", 1))
    seen_url = set()
    for pno in range(pages):
        if not url or url in seen_url:
            break
        seen_url.add(url)
        try:
            page = fetch_url(url)
        except Exception as e:
            errors.append("第%d页抓取失败：%s" % (pno + 1, repr(e)[:160]))
            break
        try:
            found, next_url = parse_list_page(page, url, src)
        except Exception as e:
            errors.append("第%d页解析失败：%s" % (pno + 1, repr(e)[:160]))
            break
        for it in found:
            it["always_recommend"] = bool(src.get("always_recommend", False))
        if not found:
            errors.append("第%d页未解析到条目（页面结构可能已变化）" % (pno + 1))
        out.extend(found)
        url = next_url
    return src, out, errors


def fetch_all(enrich=True, max_pages=None):
    sources = [s for s in get_sources() if s.get("enabled", True)]
    conn = _db()
    try:
        known = {row[0] for row in conn.execute("SELECT id FROM items")}
    finally:
        conn.close()
    new_items = []
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    arxiv_pending = []   # 需要补摘要的 arXiv 新条目
    detail_pending = []  # 需要补详情的普通来源新条目

    # 并发抓取已启用来源的列表页。
    source_results = []
    try:
        from concurrent.futures import ThreadPoolExecutor, as_completed
        with ThreadPoolExecutor(max_workers=8) as ex:
            futures = {ex.submit(_fetch_source, s, max_pages): s for s in sources}
            for f in as_completed(futures):
                try:
                    source_results.append(f.result())
                except Exception as exc:
                    source_results.append((futures[f], [], [str(exc)[:160]]))
    except Exception as exc:
        source_results = [(s, [], [str(exc)[:160]]) for s in sources]

    fetch_errors = []
    for src, found, errs in source_results:
        for e in errs:
            fetch_errors.append(src.get("name", src.get("id", "来源")) + "：" + e)
        for it in found:
            if it["id"] in known:
                continue
            known.add(it["id"])
            it["first_seen"] = now
            it["fetched_at"] = now
            # 全收录来源（期刊/GitHub/教育部门）列表页信息已足够，跳过逐条详情抓取
            if enrich:
                if src.get("parser") == "arxiv":
                    arxiv_pending.append(it)
                elif not it.get("always_recommend"):
                    detail_pending.append(it)
            new_items.append(it)

    # 并发补详情：arXiv 摘要 + 普通来源详情，一次并行跑完
    try:
        from concurrent.futures import ThreadPoolExecutor
        pending = [("arxiv", x) for x in arxiv_pending] + [("detail", x) for x in detail_pending]
        if pending:
            def _enrich(pair):
                kind, item = pair
                try:
                    return enrich_arxiv(item) if kind == "arxiv" else enrich_detail(item)
                except Exception:
                    return item
            with ThreadPoolExecutor(max_workers=12) as ex:
                list(ex.map(_enrich, pending))
    except Exception:
        pass

    # 抓取可能耗时数分钟。仅插入新条目，避免覆盖同时保存的批注、收藏，或复活已删除的记录。
    conn = _db()
    try:
        with conn:
            for it in new_items:
                _upsert(conn, it, insert_only=True)
        added = conn.total_changes
        total = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
    finally:
        conn.close()
    state = load_json(_sp("state.json"), {})
    state["last_fetch"] = now
    state["total"] = total
    state["fetch_errors"] = fetch_errors[:30]  # 保留最近一次抓取的失败原因
    save_json(_sp("state.json"), state)
    return {"added": added, "total": total, "last_fetch": now,
            "errors": fetch_errors[:30]}


# ---------- 查询接口 ----------
def _matches(item, view, source=""):
    if source and item.get("source_id") != source:
        return False
    if view == "recommended":
        return item["recommended"]
    if view == "filtered":
        return not item["recommended"]
    if view == "manual":
        return item.get("source_id") == "manual"
    return view not in ("starred", "saved") or bool(item.get(view))


def query_items(view="recommended", limit=200, source="", offset=0):
    persona = get_persona()
    feedback = _feedback()
    items = [classify(it, persona, feedback) for it in get_items()]
    rows = [d for d in items if _matches(d, view, source)]
    rows.sort(key=lambda d: (d.get("date") or (d.get("first_seen") or "")[:10],
                             d.get("first_seen") or ""), reverse=True)
    if view == "recommended" and persona.get("smart", True):
        rows = recommender.rank(items, rows, persona.get("learn_opens", False), _sem_normalize,
                                space=_db_path())
    return rows[offset:offset + limit]


def opportunity_board(today=None):
    """主动扫描公开订阅和联网入库内容。原文仅用于解析，不返回笔记和全文。"""
    persona = get_persona()
    feedback = _feedback()
    conn = _db()
    try:
        statuses = {r["item_id"]: dict(r) for r in conn.execute("SELECT * FROM opportunities")}
        rows = conn.execute("""
            SELECT id, title, date, first_seen, summary, zh, source_id, source_name,
                url, starred, saved, always_recommend, substr(content,1,6000) AS content
            FROM items WHERE source_id!='manual' ORDER BY date DESC, first_seen DESC
        """)
        items = [classify(dict(row), persona, feedback) for row in rows]
    finally:
        conn.close()
    return opportunities.analyze(items, persona, statuses, today)


def update_opportunity(item_id, action, value):
    """按单个步骤增量更新，勾选时自动跟进；停止跟进保留已完成步骤。"""
    if not isinstance(item_id, str) or not item_id:
        return {"ok": False, "error": "缺少条目标识"}
    if action == "track" and type(value) is bool:
        sql, params = "UPDATE opportunities SET tracked=? WHERE item_id=?", (int(value), item_id)
    elif action == "step" and isinstance(value, dict) and type(value.get("index")) is int and \
            0 <= value["index"] < 3 and type(value.get("checked")) is bool:
        bit = 1 << value["index"]
        sql = "UPDATE opportunities SET tracked=1, done=(done & ?) | ? WHERE item_id=?"
        params = (7 ^ bit, bit if value["checked"] else 0, item_id)
    else:
        return {"ok": False, "error": "跟进参数无效"}
    conn = _db()
    try:
        with conn:
            row = conn.execute("SELECT source_id FROM items WHERE id=?", (item_id,)).fetchone()
            if not row or row["source_id"] == "manual":
                return {"ok": False, "error": "没有找到对应文章"}
            conn.execute("INSERT OR IGNORE INTO opportunities(item_id) VALUES (?)", (item_id,))
            conn.execute(sql, params)
            result = conn.execute("SELECT tracked, done FROM opportunities WHERE item_id=?", (item_id,)).fetchone()
            return {"ok": True, "tracked": bool(result["tracked"]), "done": result["done"]}
    finally:
        conn.close()


def digest(limit=15):
    persona = get_persona()
    rec = query_items("recommended", limit=limit)
    lines = ["【NOMAD 每日简报】", "关注方向：%s" % (
        "、".join(_terms(persona.get("care", ""))) or "未设置"),
        ""]
    lines.extend(opportunities.brief(opportunity_board()))
    for i, d in enumerate(rec, 1):
        lines.append("%d. [%s] %s" % (i, d.get("date") or "日期未知", d["title"]))
        lines.append("   推荐理由　%s" % (d.get("why") or d["reason"]))
        lines.append("   来源：%s" % d["source_name"])
        if d.get("url"):
            lines.append("   链接：%s" % d["url"])
        if d.get("attachments"):
            lines.append("   附件：%s" % "、".join(d["attachments"]))
        lines.append("")
    state = load_json(_sp("state.json"), {})
    lines.append("—— 本次摘录 %d 条推荐，上次更新 %s" % (
        len(rec), state.get("last_fetch", "尚未更新")))
    return "\n".join(lines)


def stats():
    persona = get_persona()
    all_items = get_items()
    feedback = _feedback()
    cls = [classify(it, persona, feedback) for it in all_items]
    state = load_json(_sp("state.json"), {})
    return {
        "total": len(all_items),
        "manual": sum(d.get("source_id") == "manual" for d in all_items),
        "feedback": {
            "likes": sum(d["interest"] == 1 for d in cls),
            "dislikes": sum(d["interest"] == -1 for d in cls),
            "opens": sum(d["opened"] for d in cls),
            "kept": sum((d["starred"] or d["saved"]) and d["source_id"] != "manual" for d in cls),
        },
        "recommended": sum(1 for d in cls if d["recommended"]),
        "filtered": sum(1 for d in cls if not d["recommended"]),
        "starred": sum(1 for d in all_items if d.get("starred")),
        "saved": sum(1 for d in all_items if d.get("saved")),
        "sources": sum(1 for s in get_sources() if s.get("enabled", True)),
        "last_fetch": state.get("last_fetch", "尚未抓取"),
        "fetch_errors": state.get("fetch_errors", []),
    }


# ---------- 本地全文搜索 ----------
def _search_tokens(query):
    """把查询切成小写词元；中文按连续片段保留，英文按字母数字切分。"""
    q = (query or "").strip().lower()
    if not q:
        return []
    # 英文/数字词 + 中文连续片段，都作为独立词元
    return [t for t in re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]+", q) if t]


def _snippet(text, tokens, width=110):
    """在文本里找第一个命中位置，截取一段上下文（用于结果片段）。"""
    text = (text or "").strip()
    if not text:
        return ""
    low = text.lower()
    pos = -1
    for t in tokens:
        i = low.find(t)
        if i >= 0 and (pos < 0 or i < pos):
            pos = i
    if pos < 0:
        return text[:width]
    start = max(0, pos - 30)
    end = min(len(text), pos + width)
    return ("…" if start > 0 else "") + text[start:end] + ("…" if end < len(text) else "")


def search_items(query, view="all", limit=100, source_id="", offset=0):
    """本地全文搜索：标题/摘要/来源/链接加权打分，纯标准库实现。

    打分规则：标题命中权重 5，摘要 3，来源 2，链接 1；每个词元命中任一字段即计分，
    多词元累加，全部命中比部分命中额外加权，保证"都包含"的结果排前面。
    """
    tokens = _search_tokens(query)
    if not tokens:
        return {"query": query or "", "count": 0, "items": []}

    persona = get_persona()
    feedback = _feedback()
    scored = []
    for raw in get_items(include_content=True):
        title = (raw.get("title") or "").lower()
        summary = (raw.get("summary") or "").lower()
        source = (raw.get("source_name") or "").lower()
        url = (raw.get("url") or "").lower()
        zh = (raw.get("zh") or "").lower()       # 服务端持久化的中文翻译
        content = (raw.get("content") or "").lower()  # 本地存档正文
        note = (raw.get("user_note") or "").lower()   # 用户批注

        total = 0
        hit_all = True
        for tok in tokens:
            s = 0
            if tok in title:
                s += 5
            if tok in summary:
                s += 3
            if tok in source:
                s += 2
            if tok in url:
                s += 1
            if tok in zh:
                s += 3
            if tok in note:
                s += 2
            if tok in content:
                s += 1
            if s == 0:
                hit_all = False
            total += s
        if total == 0:
            continue
        if hit_all:
            total += 10  # 全词命中加权

        d = classify(raw, persona, feedback)
        if not _matches(d, view, source_id):
            continue
        d["match_score"] = total
        # 片段优先取真正命中的字段，让正文/翻译搜索也能看到上下文
        fields = [raw.get("summary") or "", raw.get("zh") or "",
                  raw.get("user_note") or "", raw.get("content") or "",
                  raw.get("title") or ""]
        snippet = ""
        for fld in fields:
            low = fld.lower()
            if any(t in low for t in tokens):
                snippet = _snippet(fld, tokens)
                break
        d["snippet"] = snippet or _snippet(raw.get("summary") or raw.get("title") or "", tokens)
        d.pop("content", None)
        scored.append(d)

    # 稳定排序：先按日期倒序，再按匹配分倒序 → 分数优先、同分新日期在前
    scored.sort(key=lambda x: (x.get("date") or ""), reverse=True)
    scored.sort(key=lambda x: x["match_score"], reverse=True)
    return {"query": query or "", "count": len(scored), "items": scored[offset:offset + limit]}


# ---------- Tavily 联网搜索（服务端持有密钥，前端不接触） ----------



def get_tavily_key():
    """读取服务端保存的 Tavily 密钥；未配置返回空串。"""
    key_path = _sp("tavily_key.txt")
    try:
        if os.path.exists(key_path):
            with open(key_path, "r", encoding="utf-8") as f:
                return f.read().strip()
    except Exception:
        pass
    return ""


def set_tavily_key(key):
    """保存/清空 Tavily 密钥。前端只提交布尔状态，实际值留在本机。"""
    key_path = _sp("tavily_key.txt")
    key = (key or "").strip()
    if key:
        tmp = key_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(key)
        os.replace(tmp, key_path)
    elif os.path.exists(key_path):
        os.remove(key_path)
    return {"ok": True, "configured": bool(key)}


def tavily_search_proxy(question, max_results=8):
    """服务端代为调用 Tavily，密钥不出本机，避免前端明文暴露。"""
    key = get_tavily_key()
    if not key:
        return {"error": "联网搜索密钥未配置，请先在「我的人设」页设置。"}
    payload = json.dumps({
        "query": question,
        "search_depth": "basic",
        "max_results": max(1, min(20, int(max_results))),
        "topic": "general",
        "include_answer": False,
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.tavily.com/search",
        data=payload,
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 401:
            return {"error": "密钥无效或已过期，请重新设置。"}
        if e.code == 429:
            return {"error": "免费额度已用完或请求过快，请稍后再试。"}
        return {"error": "搜索失败（HTTP %d）" % e.code}
    except Exception as e:
        return {"error": "联网失败：%s" % repr(e)}
    results = [{"title": x.get("title", ""), "url": x.get("url", ""),
                "snippet": x.get("content", "")} for x in (data.get("results") or [])]
    return {"results": results, "used": (data.get("usage") or {}).get("credits", 1)}


# ---------- 导出（P2）----------
def export_items(fmt="json", view="all", include_content=False):
    """导出收藏/全部条目为 JSON 或 Markdown，含批注/翻译/推荐理由等用户数据。
    返回 {"text": ..., "filename": ...}，由服务端加下载头返回。"""
    items = query_items(view, limit=10 ** 9)
    for item in items:
        for field in ("opened", "interest", "matched", "why"):
            item.pop(field, None)
    if include_content:
        full = {d["id"]: d for d in get_items(include_content=True)}
        for d in items:
            d["content"] = (full.get(d["id"]) or {}).get("content", "")
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    view_names = {"recommended": "推荐", "filtered": "已过滤",
                  "starred": "收藏", "saved": "资料库", "manual": "我的记录", "all": "全部"}
    label = view_names.get(view, view)
    if fmt == "md":
        text = _export_markdown(items, now, label, include_content)
        ext = "md"
    else:
        doc = {
            "app": "NOMAD 信息助手",
            "exported_at": now,
            "view": label,
            "count": len(items),
            "items": items,
        }
        text = json.dumps(doc, ensure_ascii=False, indent=2)
        ext = "json"
    filename = "NOMAD_%s_%s.%s" % (label, datetime.now().strftime("%Y%m%d_%H%M"), ext)
    return {"text": text, "filename": filename, "count": len(items)}


def _export_markdown(items, now, label, include_content):
    lines = ["# NOMAD 信息助手 · 导出", "",
             "> 导出时间：%s　范围：%s　共 %d 条" % (now, label, len(items)), ""]
    for i, d in enumerate(items, 1):
        lines.append("## %d. %s" % (i, (d.get("title") or "").replace("\n", " ")))
        lines.append("")
        meta = []
        if d.get("date"):
            meta.append("日期：" + d["date"])
        if d.get("source_name"):
            meta.append("来源：" + d["source_name"])
        meta.append("判定：" + ("推荐" if d.get("recommended") else "已过滤"))
        if d.get("starred"):
            meta.append("★ 已收藏")
        lines.append(" · ".join(meta))
        lines.append("")
        if d.get("url"):
            lines.append("原文：" + d["url"])
            lines.append("")
        if d.get("zh"):
            lines.append("> 中文摘要：" + d["zh"].replace("\n", " "))
            lines.append("")
        if d.get("reason"):
            lines.append("推荐理由：" + d["reason"])
            lines.append("")
        if d.get("user_note"):
            lines.append("**我的批注：** " + d["user_note"].replace("\n", " "))
            lines.append("")
        if d.get("summary"):
            lines.append("简介：" + d["summary"].replace("\n", " "))
            lines.append("")
        if include_content and d.get("content"):
            lines.append("<details><summary>正文全文</summary>")
            lines.append("")
            lines.append(d["content"])
            lines.append("")
            lines.append("</details>")
            lines.append("")
        if d.get("attachments"):
            lines.append("附件：" + "、".join(d["attachments"]))
            lines.append("")
    return "\n".join(lines)


# ---------- 语义检索（P2：同义词归一 + TF-IDF 余弦，纯标准库）----------
# 把常见同义/中英叫法归一到规范词，让"意思相同、字面不同"也能命中。
_SEM_ALIAS = [
    ("artificial intelligence", "人工智能"), ("machine learning", "机器学习"),
    ("deep learning", "深度学习"), ("natural language processing", "自然语言处理"),
    ("large language model", "大语言模型"), ("computer vision", "计算机视觉"),
    ("open source", "开源"), ("source code", "源代码"),
    ("ai", "人工智能"), ("ml", "机器学习"), ("dl", "深度学习"),
    ("nlp", "自然语言处理"), ("llm", "大语言模型"), ("cv", "计算机视觉"),
    ("paper", "论文"), ("文献", "论文"), ("文章", "论文"),
    ("contest", "竞赛"), ("competition", "竞赛"), ("比赛", "竞赛"),
    ("notice", "通知"), ("announcement", "公告"),
    ("tutorial", "教程"), ("guide", "指南"), ("manual", "手册"),
    ("project", "项目"), ("repo", "仓库"), ("repository", "仓库"),
    ("database", "数据库"), ("embedding", "向量"), ("vector", "向量"),
    ("model", "模型"), ("agent", "智能体"), ("robot", "机器人"),
    ("job", "招聘"), ("hiring", "招聘"), ("校招", "招聘"), ("招新", "招聘"),
    (" seminar", "讲座"), ("lecture", "讲座"),
]
_SEM_ALIAS_RE = []
for _a, _c in sorted(_SEM_ALIAS, key=lambda x: -len(x[0])):
    try:
        _SEM_ALIAS_RE.append((re.compile(r"(?<![a-z0-9])" + re.escape(_a.strip()) +
                                         r"(?![a-z0-9])", re.I), _c))
    except Exception:
        pass

_SEM_CACHE = {}
_SEM_LOCK = threading.Lock()


def _sem_normalize(text):
    t = (text or "").lower()
    for rx, canon in _SEM_ALIAS_RE:
        t = rx.sub(canon, t)
    return t


def _sem_tokens(text):
    """中文生成单字 + 相邻双字(bigram)，英文/数字按单词，兼顾召回与区分度。"""
    text = _sem_normalize(text)
    out = []
    for m in re.finditer(r"[a-z0-9]+|[\u4e00-\u9fff]+", text):
        s = m.group()
        if s[0].isdigit() or ("a" <= s[0] <= "z"):
            out.append(s)
        else:
            for i, ch in enumerate(s):
                out.append(ch)
                if i + 1 < len(s):
                    out.append(s[i:i + 2])
    return out


def _sem_build_index(items):
    """构建 TF-IDF 索引（按空间缓存）。返回 (idf, [(item, 归一化向量)...])。"""
    n = len(items)
    if not n:
        return {}, [], items
    docs, df = [], {}
    for d in items:
        text = " ".join([(d.get("title") or ""), (d.get("summary") or ""),
                         (d.get("zh") or ""), (d.get("user_note") or ""),
                         (d.get("source_name") or ""), (d.get("content") or "")[:5000]])
        tf = {}
        for t in _sem_tokens(text):
            tf[t] = tf.get(t, 0) + 1
        docs.append((d, tf))
        for t in tf:
            df[t] = df.get(t, 0) + 1
    idf = {t: math.log((n + 1) / (c + 1)) + 1.0 for t, c in df.items()}
    vecs = []
    for d, tf in docs:
        vec = {t: (1 + math.log(f)) * idf.get(t, 0.0) for t, f in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        vecs.append((d, {t: v / norm for t, v in vec.items()}))
    return idf, vecs, items


def semantic_search(query, view="all", limit=100, source_id="", offset=0):
    """语义检索：TF-IDF 余弦相似度 + 同义词归一。零依赖、纯标准库。"""
    qtokens = _sem_tokens(query)
    if not qtokens:
        return {"query": query or "", "count": 0, "items": [], "engine": "tfidf"}

    # 缓存包含展示属性，等长编辑、收藏或存入库也需要立即更新。
    probe = get_items(include_content=True)
    fingerprint = hashlib.sha256(repr(probe).encode("utf-8")).digest()
    key = _db_path()
    with _SEM_LOCK:
        cached = _SEM_CACHE.get(key)
        if not cached or cached[0] != fingerprint:
            idf, vecs, items = _sem_build_index(probe)
            if key not in _SEM_CACHE and len(_SEM_CACHE) >= 8:
                _SEM_CACHE.pop(next(iter(_SEM_CACHE)))
            _SEM_CACHE[key] = (fingerprint, idf, vecs, items)
        else:
            _, idf, vecs, items = cached

    qtf = {}
    for t in qtokens:
        qtf[t] = qtf.get(t, 0) + 1
    qvec = {t: (1 + math.log(f)) * idf.get(t, 0.0) for t, f in qtf.items()}
    qnorm = math.sqrt(sum(v * v for v in qvec.values())) or 1.0
    qvec = {t: v / qnorm for t, v in qvec.items()}

    persona = get_persona()
    feedback = _feedback()
    scored = []
    for d, vec in vecs:
        sim = 0.0
        for t, w in qvec.items():
            if t in vec:
                sim += w * vec[t]
        if sim <= 0:
            continue
        cls = classify(d, persona, feedback)
        if not _matches(cls, view, source_id):
            continue
        cls.pop("content", None)
        cls["match_score"] = round(sim * 100, 1)  # 相似度：0~100
        # 片段取最相关的正文/摘要片段
        fields = [(d.get("summary") or ""), (d.get("zh") or ""),
                  (d.get("user_note") or ""), (d.get("content") or ""),
                  (d.get("title") or "")]
        snippet = ""
        for f in fields:
            low = f.lower()
            if any(t in low for t in qtokens):
                snippet = _snippet(f, qtokens)
                break
        cls["snippet"] = snippet or _snippet(d.get("summary") or d.get("title") or "", qtokens)
        scored.append(cls)
    scored.sort(key=lambda x: x.get("date") or "", reverse=True)
    scored.sort(key=lambda x: x["match_score"], reverse=True)
    return {"query": query or "", "count": len(scored),
            "items": scored[offset:offset + limit], "engine": "tfidf"}

