"""TVBox 爬虫公共片段（每个爬虫文件自带一份，CatVodSpider 不允许本地 import）。"""
import base64
import json
import re
from urllib.parse import quote

TIMEOUT = 15000
DEFAULT_PIC = "https://inews.gtimg.com/newsapp_bt/0/13263837859/1000"
ALI_SHARE = re.compile(r"(https://www\.(alipan|aliyundrive)\.com/s/[^\"']+)")


def _text(html):
    t = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", str(html or ""))
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    for a, b in (("&amp;", "&"), ("&nbsp;", " "), ("&lt;", "<"), ("&gt;", ">"),
                 ("&quot;", '"'), ("&#39;", "'"), ("&middot;", "·")):
        t = t.replace(a, b)
    return re.sub(r"\s+", " ", t).strip()


def _attr(block, name):
    m = re.search(name + r"\s*=\s*[\x22\x27]([^\x22\x27]*)[\x22\x27]", str(block or ""), re.I)
    return m.group(1) if m else ""


VOID_TAGS = ("img", "br", "input", "meta", "link", "hr", "source")


def _open_tags(html, tok):
    """支持 tag/缺省标签 + #id + 多个 .class + [attr] / [attr=val] / [attr^=val]。"""
    tok = str(tok or "").strip()
    if not tok:
        return []
    m = re.match(r"^([a-zA-Z][a-zA-Z0-9]*)?((?:[#.][\w-]+|\[[^\]]+\])*)$", tok)
    if not m:
        return []
    tag = m.group(1) or "[a-zA-Z][a-zA-Z0-9]*"
    sel = m.group(2) or ""
    idd, classes, attrs = "", [], []
    for part in re.findall(r"[#.][\w-]+|\[[^\]]+\]", sel):
        if part[0] == "#":
            idd = part[1:]
        elif part[0] == ".":
            classes.append(part[1:])
        else:
            body = part[1:-1]
            if "^=" in body:
                k, v = body.split("^=", 1)
                attrs.append((k.strip(), v.strip().strip('"\''), True))
            elif "=" in body:
                k, v = body.split("=", 1)
                attrs.append((k.strip(), v.strip().strip('"\''), False))
            else:
                attrs.append((body.strip(), None, False))
    out = []
    for mm in re.finditer(r"<(" + tag + r")\b([^>]*)>", str(html or ""), re.I):
        if idd and _attr(mm.group(0), "id") != idd:
            continue
        if classes:
            cl = _attr(mm.group(0), "class").split()
            if not all(c in cl for c in classes):
                continue
        ok = True
        for k, v, pref in attrs:
            av = _attr(mm.group(0), k)
            if v is None:
                if not av:
                    ok = False
                    break
            elif pref:
                if not av.startswith(v):
                    ok = False
                    break
            elif av != v:
                ok = False
                break
        if not ok:
            continue
        out.append((mm.group(0), mm.start()))
    return out

def _block(html, open_tag, start=None):
    m = re.match(r"<([a-zA-Z][a-zA-Z0-9]*)", str(open_tag or ""))
    if not m:
        return open_tag
    tag = m.group(1).lower()
    if tag in VOID_TAGS:
        return open_tag
    text = str(html or "")
    if start is None:
        start = text.find(open_tag)
    if start < 0:
        return open_tag
    depth, pos = 0, start
    pat = re.compile(r"<(/?)%s\b[^>]*>" % re.escape(tag), re.I)
    while True:
        mm = pat.search(text, pos)
        if not mm:
            return text[start:]
        if mm.group(1) == "/":
            depth -= 1
            if depth == 0:
                return text[start:mm.end()]
        elif not mm.group(0).endswith("/>"):
            depth += 1
        pos = mm.end()


def _sel_tokens(sel):
    """按空白/ > 拆分选择器，但保留 [] 与 () 内的空格（如 [rel=category tag]）。"""
    out = []
    buf = ""
    depth = 0
    for ch in str(sel or ""):
        if ch in "[(":
            depth += 1
            buf += ch
        elif ch in "])":
            depth = max(0, depth - 1)
            buf += ch
        elif depth == 0 and (ch.isspace() or ch == ">"):
            if buf.strip():
                out.append(buf.strip())
            buf = ""
        else:
            buf += ch
    if buf.strip():
        out.append(buf.strip())
    return out


def _select(html, selector):
    """支持逗号分组、空格后代、> 子代、:has(x) 的极简选择器。"""
    out = []
    for part in [p.strip() for p in str(selector or "").split(",") if p.strip()]:
        has = re.search(r":has\(([^)]+)\)", part)
        base = part[:has.start()] if has else part
        tokens = _sel_tokens(base)
        cur = [str(html or "")]
        for tok in tokens:
            nxt = []
            for block in cur:
                for open_tag, pos in _open_tags(block, tok):
                    nxt.append(_block(block, open_tag, pos))
            cur = nxt
            if not cur:
                break
        if has:
            cur = [b for b in cur if _select(b, has.group(1))]
        out.extend(cur)
    return out


class NetSpider:
    """self.net 的薄封装：先查 error 再查 code。"""

    def __init__(self, net):
        self.net = net

    def get(self, url, headers=None, charset=None):
        opts = {"timeout": TIMEOUT, "headers": dict(headers or {})}
        if charset:
            opts["buffer"] = 3
        resp = self.net.req(url, opts)
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp["error"], url))
        code = resp.get("code") or 0
        content = resp.get("content")
        if charset and isinstance(content, (bytes, bytearray)):
            content = bytes(content).decode(charset, "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return content or ""

    def post(self, url, fields, headers=None, charset=None):
        body = "&".join("%s=%s" % (k, quote(str(v))) for k, v in fields.items())
        h = dict(headers or {})
        h.setdefault("Content-Type", "application/x-www-form-urlencoded")
        opts = {"timeout": TIMEOUT, "headers": h, "method": "POST", "body": body}
        if charset:
            opts["buffer"] = 3
        resp = self.net.req(url, opts)
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp["error"], url))
        code = resp.get("code") or 0
        content = resp.get("content")
        if charset and isinstance(content, (bytes, bytearray)):
            content = bytes(content).decode(charset, "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return content or ""

    def json(self, url, headers=None):
        text = self.get(url, headers)
        try:
            return json.loads(text)
        except Exception:
            raise RuntimeError("JSON 解析失败: %s" % url)



try:
    from base.spider import Spider as BaseSpider
except Exception:  # 本地验证环境没有 base.spider 时兜底
    class BaseSpider:
        def page(self, items, pg, limit=20):
            st = (pg - 1) * limit
            return {"list": items[st:st + limit], "page": pg,
                    "pagecount": max(pg, (len(items) + limit - 1) // limit), "limit": len(items)}

        def proxyUrl(self, params):
            return (params or {}).get("url", "")






class Spider(BaseSpider):
    """懂片帝（dongpian18.com），来源 jar/spider.jar → com.github.catvod.spider.DongPian。

    站点是带签名头的 JSON API，jar 里全部算法已还原：
      · 每次请求带 5 个 x-ai-movie-* 头，签名 = HMAC-SHA256(key, "METHOD\nPATH\n时间戳\n随机16字节hex")
        其中 key 为 jar 内置的 64 位十六进制串，timestamp = 毫秒时间戳，nonce = 随机 16 字节 hex
      · 播放前先 POST /v1/users/anonymous 拿 ai_movie_session cookie（jar 的 this.d）
      · 分类 /v1/browse/catalog（kind=series/movie/short_drama/anime/variety/documentary/sports）
      · 详情 /v1/catalog/<id>/detail + /v1/catalog/<id>/episodes?limit=500&offset=0
      · 播放 /v1/playback/resolve/<episode_token>?view=compact → line_options[]，
        每项 url 形如 resolve://<ticket>，再用 POST /v1/playback/resolve-line?view=compact
        带 {"ticket": ...} 换到 line.url（真实 m3u8）
      · 搜索 /v1/browse/catalog?...&q=
    """

    BASE = "https://dongpian18.com"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36")
    HMAC_KEY = "8b9a908a05eac640e1ee06f52acaa741bfe4ba9e004eeffdbeb635e532e06666"
    CLASSES = [("series", "剧集"), ("movie", "电影"), ("short_drama", "短剧"),
               ("anime", "动漫"), ("variety", "综艺"), ("documentary", "纪录片"),
               ("sports", "体育")]
    SKIP_WORDS = ["预告", "花絮"]

    def __init__(self):
        self.net = None
        self.session = ""

    def init(self, extend=None):
        self.session = ""

    # ---------- 签名 ----------
    def _headers(self, method, path, with_body=False):
        import hashlib
        import hmac as _hmac
        import os
        import time as _time
        ts = str(int(_time.time() * 1000))
        nonce = os.urandom(16).hex()
        msg = "%s\n%s\n%s\n%s" % (method.upper(), path, ts, nonce)
        sig = _hmac.new(self.HMAC_KEY.encode("utf-8"), msg.encode("utf-8"),
                        hashlib.sha256).hexdigest()
        h = {"User-Agent": self.UA, "x-ai-movie-timestamp": ts,
             "x-ai-movie-nonce": nonce, "x-ai-movie-signature": sig,
             "x-ai-movie-client-name": "movie-search-frontend",
             "x-ai-movie-client-version": "1.0.0",
             "x-ai-movie-protocol-version":
                 "2026-07-05.library-v2.playback-v1"}
        if with_body:
            h["Content-Type"] = "application/json"
        if self.session:
            h["Cookie"] = self.session
        return h

    # ---------- 底层 ----------
    def _call(self, method, path, body=None):
        h = self._headers(method, path, with_body=(body is not None))
        opts = {"timeout": TIMEOUT, "headers": h, "method": method.upper()}
        if body is not None:
            opts["body"] = body
        r = self.net.req(self.BASE + path, opts)
        if r.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (r.get("error"), path))
        code = r.get("code") or 0
        c = r.get("content")
        if isinstance(c, (bytes, bytearray)):
            c = bytes(c).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, path))
        try:
            return json.loads(c or "{}")
        except Exception:
            raise RuntimeError("JSON 解析失败: %s" % path)

    def _anon(self):
        """拿匿名会话 cookie（失败不阻塞，播放时还会重试一次）。"""
        if self.session:
            return self.session
        h = self._headers("POST", "/v1/users/anonymous", with_body=True)
        r = self.net.req(self.BASE + "/v1/users/anonymous",
                         {"timeout": TIMEOUT, "headers": h, "method": "POST",
                          "body": "{}"})
        if r.get("error"):
            return ""
        hdrs = r.get("headers") or {}
        sc = hdrs.get("set-cookie") or hdrs.get("Set-Cookie") or ""
        if isinstance(sc, list):
            sc = "; ".join(sc)
        if sc:
            first = str(sc).split(";")[0].strip()
            if first.startswith("ai_movie_session=") and not first.startswith("ai_movie_session=;"):
                self.session = first
        return self.session

    # ---------- 条目 ----------
    @staticmethod
    def _card(it):
        if not isinstance(it, dict):
            return None
        vid = it.get("selected_variant_id") or ""
        if not vid:
            seasons = it.get("seasons") or []
            if seasons and isinstance(seasons[0], dict):
                vid = seasons[0].get("variant_id") or ""
        if not vid:
            vid = it.get("id") or ""
        if not vid:
            return None
        return {"vod_id": vid,
                "vod_name": it.get("title") or "",
                "vod_pic": it.get("poster_url") or "",
                "vod_remarks": str(it.get("remarks") or it.get("year") or "")}

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        classes = [{"type_id": t, "type_name": n} for t, n in self.CLASSES]
        items = []
        seen = set()
        data = self._call("GET", "/v1/feed/home?scope=public&mode=preview&sections=8&cards=12")
        for sec in (data.get("sections") or []):
            for card in (sec.get("cards") or []):
                item = self._card(card)
                if item and item["vod_id"] not in seen:
                    seen.add(item["vod_id"])
                    items.append(item)
        return {"class": classes, "list": items}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        try:
            num = int(str(pg))
        except Exception:
            num = 1
        path = ("/v1/browse/catalog?sort=trending&window=week&kind=%s&page=%d&limit=24"
                % (quote(str(tid)), num))
        data = self._call("GET", path)
        items = []
        for c in (data.get("cards") or []):
            it = self._card(c)
            if it:
                items.append(it)
        total = ((data.get("pagination") or {}).get("total") or 0)
        pagecount = num + 1
        if total:
            pagecount = max(1, -(-int(total) // 24))
        return {"list": items, "page": num, "pagecount": pagecount,
                "limit": 24, "total": total or len(items)}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        result = []
        for vid in ids:
            vid = str(vid)
            data = self._call("GET", "/v1/catalog/%s/detail" % quote(vid, safe=""))
            if not data:
                continue
            eps = data.get("episodes") or []
            if not eps:
                try:
                    e2 = self._call("GET", "/v1/catalog/%s/episodes?limit=500&offset=0"
                                    % quote(vid, safe=""))
                    eps = e2.get("episodes") or []
                except Exception:
                    eps = []
            play_eps = []
            for i, ep in enumerate(eps):
                if not isinstance(ep, dict):
                    continue
                token = ep.get("token") or ""
                if not token:
                    continue
                title = ep.get("title") or ("第%s集" % (ep.get("number") or (i + 1)))
                play_eps.append("%s$%s" % (title, token))
            result.append({
                "vod_id": vid,
                "vod_name": data.get("title") or "",
                "vod_pic": data.get("poster_url") or "",
                "vod_remarks": data.get("remarks") or data.get("episode_progress_text") or "",
                "vod_year": str(data.get("year") or ""),
                "vod_area": data.get("area") or "",
                "vod_actor": "/".join(str(x) for x in (data.get("actors") or [])),
                "vod_director": "/".join(str(x) for x in (data.get("directors") or [])),
                "vod_content": data.get("description") or "",
                "vod_play_from": "懂片帝" if play_eps else "",
                "vod_play_url": "#".join(play_eps),
            })
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        token = str(id or "")
        if "$" in token:
            token = token.split("$", 1)[-1]
        self._anon()
        data = self._call("GET", "/v1/playback/resolve/%s?view=compact"
                          % quote(token, safe=""))
        lines = data.get("line_options") or []
        if not lines:
            return {"parse": 0, "url": "", "msg": "播放解析失败：无可用线路",
                    "header": json.dumps(self.headers_check()), "jx": "", "playUrl": ""}
        # jar 会按 label 把当前 flag 的线路置前，并跳过预告/花絮；这里做等价处理
        ordered = [x for x in lines if isinstance(x, dict)]
        if flag:
            for i, x in enumerate(ordered):
                if (x.get("label") or "") == str(flag):
                    ordered.insert(0, ordered.pop(i))
                    break
        tries = 0
        for x in ordered:
            label = x.get("label") or ""
            if any(w in label for w in self.SKIP_WORDS):
                continue
            tries += 1
            if tries > 6:
                break
            url = x.get("url") or ""
            if url.startswith("resolve://"):
                ticket = url[len("resolve://"):]
                body = json.dumps({"ticket": ticket})
                line = None
                try:
                    j2 = self._call("POST", "/v1/playback/resolve-line?view=compact", body)
                    line = j2.get("line")
                except Exception:
                    line = None
                if not isinstance(line, dict):
                    continue
                url = line.get("url") or ""
            if url.startswith("http") and ".jpg" not in url and ".png" not in url:
                return {"parse": 0, "url": url,
                        "header": json.dumps(self.headers_check()),
                        "jx": "", "playUrl": ""}
        return {"parse": 0, "url": "", "msg": "播放地址获取失败",
                "header": json.dumps(self.headers_check()), "jx": "", "playUrl": ""}

    def headers_check(self):
        return {"User-Agent": self.UA}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        path = ("/v1/browse/catalog?page=1&limit=20&intent=catalog_search"
                "&search_fields=all&query_mode=fast_v3&q=%s" % quote(str(key or "")))
        data = self._call("GET", path)
        items = []
        for c in (data.get("cards") or []):
            it = self._card(c)
            if it:
                items.append(it)
        return {"list": items, "page": 1, "pagecount": 1, "limit": len(items) or 20,
                "total": len(items)}
