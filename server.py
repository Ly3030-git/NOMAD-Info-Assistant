# -*- coding: utf-8 -*-
"""NOMAD 本地服务端：给桌面界面提供 HTTP API，并托管界面页面。
默认监听本机 127.0.0.1。配置 HOST、PORT 后可更改监听范围。
"""
import os
import json
import re
import hmac
import secrets
import webbrowser
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, quote

import core

BASE = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("PORT", "8731"))
# 发布平台会注入 PORT 并要求绑定 0.0.0.0；本地双击（无 PORT）默认只监听本机更安全。
# 优先级：显式 HOST 环境变量 > 按环境推断的默认值。
DEFAULT_HOST = "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1"
HOST = os.environ.get("HOST", DEFAULT_HOST)

# 本机写操作鉴权 token：进程启动时生成，注入本站的 HTML。
# 同源页面自动携带。该令牌不区分登录用户。
WRITE_TOKEN = secrets.token_urlsafe(24)

# 仅这些来源被允许执行写操作（防止 DNS rebinding / 跨站表单提交）。
# 包含本机地址与已部署的线上域名（APK/PWA 从该域名加载页面时使用）。
ALLOWED_ORIGINS = {
    "http://127.0.0.1:%d" % PORT,
    "http://localhost:%d" % PORT,
}
# 部署到自有域名时，可在启动时通过 EXTRA_ORIGINS 环境变量补充，逗号分隔：
#   EXTRA_ORIGINS=https://your-domain.example python server.py
for _o in os.environ.get("EXTRA_ORIGINS", "").split(","):
    if _o.strip():
        ALLOWED_ORIGINS.add(_o.strip().rstrip("/"))

# 抓取任务状态：按空间 sid 隔离。抓取放后台线程执行，请求立即返回，
# 前端再轮询状态；避免用户点一次更新就干等十几秒。
_FETCH_JOBS = {}
_FETCH_LOCK = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # 静默，避免刷屏

    def _send(self, code, body, ctype="application/json; charset=utf-8", headers=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False)
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        n = int(self.headers.get("Content-Length", 0))
        if not n:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception:
            return {}

    def _authorized(self):
        """写接口鉴权：token 为主防线（强随机，仅从页面 HTML 注入）。
        Origin 若存在则必须是本机或本站域名（挡跨站/DNS rebinding）；
        无 Origin（本机脚本/云端反代）时只要 token 正确即放行。"""
        token = self.headers.get("X-NOMAD-Token", "")
        if not hmac.compare_digest(token, WRITE_TOKEN):
            return False
        origin = self.headers.get("Origin", "").rstrip("/")
        if origin:
            try:
                host = urlparse(origin).hostname or ""
            except Exception:
                host = ""
            ok = (origin in ALLOWED_ORIGINS
                  or host in ("127.0.0.1", "localhost")
                  or any(host == urlparse(o).hostname for o in ALLOWED_ORIGINS))
            if not ok:
                return False
        return True

    def _deny(self):
        return self._send(403, {"ok": False, "error": "forbidden: 本机页面才能执行此操作"})

    def _apply_space(self, q):
        """读取请求里的 sid 并绑定到当前线程；无 sid 则为主空间。"""
        sid = q.get("sid", [""])[0]
        core.set_space(sid)

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        path = u.path
        if "sid" in q and not core.safe_sid(q["sid"][0]):
            return self._send(400, {"error": "空间码无效"})
        self._apply_space(q)

        if path in ("/", "/index.html"):
            return self._send(200, self._page(), "text/html; charset=utf-8")
        if path == "/api/stats":
            return self._send(200, core.stats())
        if path == "/api/opportunities":
            return self._send(200, core.opportunity_board())
        if path == "/api/fetch/status":
            sid = q.get("sid", [""])[0]
            with _FETCH_LOCK:
                job = dict(_FETCH_JOBS.get(sid, {"running": False, "result": None, "error": ""}))
            return self._send(200, job)
        if path == "/api/persona":
            return self._send(200, core.get_persona())
        if path == "/api/sources":
            return self._send(200, core.get_sources())
        if path in ("/api/items", "/api/search", "/api/semantic-search"):
            try:
                limit = max(1, int(q.get("limit", ["200" if path == "/api/items" else "100"])[0]))
                offset = max(0, int(q.get("offset", ["0"])[0]))
            except ValueError:
                return self._send(400, {"error": "分页参数不正确"})
            source = q.get("source", [""])[0]
        if path == "/api/items":
            view = q.get("view", ["recommended"])[0]
            return self._send(200, core.query_items(view, limit, source, offset))
        if path == "/api/item":
            iid = q.get("id", [""])[0]
            return self._send(200, core.get_item(iid) or {})
        if path == "/api/zh-map":
            return self._send(200, core.get_zh_map())
        if path == "/api/search":
            query = q.get("q", [""])[0]
            view = q.get("view", ["all"])[0]
            return self._send(200, core.search_items(query, view, limit, source, offset))
        if path == "/api/semantic-search":
            query = q.get("q", [""])[0]
            view = q.get("view", ["all"])[0]
            return self._send(200, core.semantic_search(query, view, limit, source, offset))
        if path == "/api/export":
            fmt = q.get("format", ["json"])[0]
            view = q.get("view", ["all"])[0]
            inc = q.get("content", ["0"])[0] == "1"
            try:
                res = core.export_items(fmt, view, inc)
            except Exception as e:
                return self._send(500, {"error": "导出失败"})
            fname = res["filename"]
            ctype = ("text/markdown; charset=utf-8" if fmt == "md"
                     else "application/json; charset=utf-8")
            disp = "attachment; filename*=UTF-8''%s" % quote(fname)
            return self._send(200, res["text"], ctype, {"Content-Disposition": disp})
        if path in ("/api/tavily-config", "/api/tavily-key"):
            # 只返回是否已配置，绝不回传密钥明文
            return self._send(200, {"configured": bool(core.get_tavily_key())})
        if path == "/api/digest":
            return self._send(200, {"text": core.digest()}, "application/json; charset=utf-8")
        if path == "/api/ask-results":
            return self._send(200, core.get_ask_results())
        if path == "/api/cloud-config":
            try:
                with open(os.path.join(BASE, "cloud_config.json"), "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                    return self._send(200, {k: cfg.get(k) for k in ("endpoint", "publishableKey")})
            except Exception:
                return self._send(200, {})
        if path == "/manifest.json":
            return self._manifest(q)
        if path in ("/icon.svg", "/icon-192.png", "/icon-512.png", "/sw.js",
                    "/dawn.webp", "/app.css", "/app.js", "/assistant.js", "/icons.js",
                    "/opportunities.js", "/opportunities.css"):
            return self._static(path)
        if path == "/.well-known/assetlinks.json":
            return self._assetlinks()
        return self._send(404, {"error": "not found"})

    def _assetlinks(self):
        """TWA 全屏所需的域名验证文件，Chrome 自动请求，不带参数。"""
        p = os.path.join(BASE, "assetlinks.json")
        try:
            with open(p, "rb") as f:
                body = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        except Exception:
            self._send(200, [])

    # 以下写接口需要本机页面 token 鉴权；ask-result/add 另需专用 key
    WRITE_ROUTES = {
        "/api/persona", "/api/sources", "/api/fetch", "/api/source/test",
        "/api/source/add", "/api/source/remove", "/api/tavily-key",
        "/api/tavily-search", "/api/ask-result/add", "/api/ask-result/remove",
        "/api/item/update", "/api/zh/save", "/api/library/save",
        "/api/recommend/feedback", "/api/recommend/clear", "/api/recommend/settings",
        "/api/opportunities/update",
        "/api/note/add", "/api/note/update", "/api/note/delete",
    }

    def do_POST(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        path = u.path
        if "sid" in q and not core.safe_sid(q["sid"][0]):
            return self._send(400, {"error": "空间码无效"})
        self._apply_space(q)

        if path in self.WRITE_ROUTES and not self._authorized():
            return self._deny()

        body = self._body()

        if path == "/api/opportunities/update":
            return self._send(200, core.update_opportunity(
                body.get("id"), body.get("action"), body.get("value")))
        if path == "/api/persona":
            return self._send(200, core.save_persona(body))
        if path == "/api/sources":
            return self._send(200, core.save_sources(body))
        if path == "/api/fetch":
            sid = q.get("sid", [""])[0]
            with _FETCH_LOCK:
                job = _FETCH_JOBS.get(sid)
                if job and job.get("running"):
                    return self._send(200, {"ok": True, "started": True, "already": True})
                _FETCH_JOBS[sid] = {"running": True, "result": None, "error": ""}

            def _run(sid=sid):
                try:
                    core.set_space(sid)  # 后台线程独立绑定空间，避免写到别人的空间
                    res = core.fetch_all(enrich=True)
                    with _FETCH_LOCK:
                        _FETCH_JOBS[sid] = {"running": False, "result": res, "error": ""}
                except Exception as e:
                    with _FETCH_LOCK:
                        _FETCH_JOBS[sid] = {"running": False, "result": None, "error": repr(e)}

            threading.Thread(target=_run, daemon=True).start()
            return self._send(200, {"ok": True, "started": True})
        if path == "/api/source/test":
            return self._send(200, core.test_source(
                body.get("url", ""), body.get("pages", 1)))
        if path == "/api/source/add":
            return self._send(200, core.add_source(
                body.get("name", ""), body.get("url", ""), body.get("pages", 1)))
        if path == "/api/source/remove":
            return self._send(200, core.remove_source(body.get("id", "")))
        if path == "/api/recommend/feedback":
            return self._send(200, core.record_feedback(body.get("id", ""), body.get("action")))
        if path == "/api/recommend/clear":
            if body.get("confirm") is not True:
                return self._send(400, {"error": "请先确认清空反馈"})
            return self._send(200, core.clear_feedback())
        if path == "/api/recommend/settings":
            if any(type(body.get(key)) is not bool for key in ("smart", "learn_opens")):
                return self._send(400, {"error": "推荐设置无效"})
            settings = dict(core.get_persona(), smart=body["smart"], learn_opens=body["learn_opens"])
            return self._send(200, core.save_persona(settings))
        if path == "/api/item/update":
            return self._send(200, core.update_item_field(
                body.get("id", ""), body.get("updates") or {}))
        if path == "/api/library/save":
            return self._send(200, core.save_to_library(
                body.get("title", ""), body.get("url", ""),
                body.get("snippet", ""), body.get("source_name", "联网搜索"),
                body.get("date", ""), body.get("content", "")))
        if path == "/api/note/add":
            return self._send(200, core.add_note(
                body.get("title", ""), body.get("content", ""),
                body.get("source_name", "我的记录"), body.get("date", ""),
                body.get("url", "")))
        if path == "/api/note/update":
            return self._send(200, core.update_note(
                body.get("id", ""), body.get("title", ""), body.get("content", ""),
                body.get("source_name"), body.get("date")))
        if path == "/api/note/delete":
            return self._send(200, core.delete_note(body.get("id", "")))
        if path == "/api/zh/save":
            return self._send(200, core.save_zh_map(body.get("zhMap") or {}))
        if path == "/api/tavily-key":
            # 密钥正文由服务端保存，前端只提交 key 值；返回时不含明文
            return self._send(200, core.set_tavily_key(body.get("key", "")))
        if path == "/api/tavily-search":
            return self._send(200, core.tavily_search_proxy(
                body.get("question", ""), body.get("max_results", 8)))
        if path == "/api/ask-result/add":
            if not core.check_ask_key(body.get("key", "")):
                return self._send(403, {"ok": False, "error": "invalid key"})
            return self._send(200, core.add_ask_result(
                body.get("question", ""), body.get("answer", ""),
                body.get("results", []), body.get("source_note", "")))
        if path == "/api/ask-result/remove":
            return self._send(200, core.remove_ask_result(body.get("id", "")))
        return self._send(404, {"error": "not found"})

    def _page(self):
        p = os.path.join(BASE, "index.html")
        with open(p, "r", encoding="utf-8") as f:
            html_text = f.read()
        # 把本机生成的写 token 注入页面，前端据此调用写接口；token 不落盘、每次启动变化
        return html_text.replace("__NOMAD_TOKEN__", WRITE_TOKEN)

    def _manifest(self, q):
        """动态生成 manifest：把访问者自带的分享码注入 id/start_url/图标。
        不再把某个固定 sharecode 硬编码进文件，避免所有安装者共享同一空间码。
        分享码只做字符白名单过滤，防止注入。"""
        p = os.path.join(BASE, "manifest.json")
        with open(p, "r", encoding="utf-8") as f:
            text = f.read()
        # 优先读 sc：发布平台会消费 sharecode 做门禁、转发时剥掉；
        # 前端改用 sc 别名传参即可绕过，同时兼容直接带 sharecode 的访问。
        sc = q.get("sc", [""])[0] or q.get("sharecode", [""])[0]
        # 白名单：只允许字母数字下划线和连字符，长度上限 64
        sc = re.sub(r"[^A-Za-z0-9_-]", "", sc or "")[:64]
        if sc:
            text = text.replace("__SC__", sc)
        else:
            # 无分享码（本地调试）时去掉整个参数，保持 manifest 干净
            text = text.replace("?sharecode=__SC__", "")
        return self._send(200, text, "application/manifest+json; charset=utf-8")

    def _static(self, path):
        name = path.lstrip("/")
        p = os.path.join(BASE, name)
        if not os.path.exists(p):
            return self._send(404, {"error": "not found"})
        ctype = {
            ".json": "application/manifest+json; charset=utf-8",
            ".svg": "image/svg+xml",
            ".png": "image/png",
            ".webp": "image/webp",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
        }.get(os.path.splitext(name)[1], "application/octet-stream")
        with open(p, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)


def main():
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    url = "http://%s:%d/" % ("127.0.0.1" if HOST == "0.0.0.0" else HOST, PORT)
    print("NOMAD 已启动：%s (bind %s:%d)" % (url, HOST, PORT))
    print("按 Ctrl+C 关闭。")
    if HOST == "127.0.0.1":
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已关闭。")
        srv.shutdown()


if __name__ == "__main__":
    main()
