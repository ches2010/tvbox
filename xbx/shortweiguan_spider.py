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
    """微短剧（api.drama.9ddm.com），来源 jar/spider.jar → com.github.catvod.spider.ShortWeiguan。

    jar 在 init 里用设备型号/品牌 + 随机 md5 组装 clientInfo 查询串，这里用等价固定值。
    """

    API = "https://api.drama.9ddm.com/drama/home"
    UA = "okhttp/5.1.0"

    def __init__(self):
        self.net = None
        self.query = ""
        self.device = ""
        self.brand = ""
        self.client = ""

    def init(self, extend=None):
        import hashlib
        import random
        self.device = "Android"
        self.brand = ""
        alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
        raw = "".join(random.choice(alphabet) for _ in range(10))
        try:
            self.client = hashlib.md5(raw.encode("utf-8")).hexdigest()
        except Exception:
            self.client = raw
        self.query = ("?version_code=1600&version_name=1.6.0&device_name=%s"
                      "&device_type=phone&is_first_day=true&is_first_24h=true"
                      "&app_launch_way=icon&default_homepage=homepage_interaction"
                      "&device_owning_firm=%s&font_scale=default&os_type=1&clientInfo=%s"
                      % (self.device, self.brand, self.client))

    def _ensure(self):
        if not self.query:
            self.init("")

    @property
    def headers(self):
        return {"User-Agent": self.UA}

    # ---------- 底层 ----------
    def _req(self, url, body=None):
        h = dict(self.headers)
        opts = {"timeout": TIMEOUT, "headers": h, "method": "GET"}
        if body is not None:
            h["Content-Type"] = "application/json"
            opts["method"] = "POST"
            opts["body"] = json.dumps(body, ensure_ascii=False)
        r = self.net.req(url, opts)
        if r.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (r.get("error"), url))
        code = r.get("code") or 0
        c = r.get("content")
        if isinstance(c, (bytes, bytearray)):
            c = bytes(c).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        try:
            return json.loads(c or "{}")
        except Exception:
            raise RuntimeError("JSON 解析失败: %s" % url)

    @staticmethod
    def _items(arr):
        out = []
        for it in arr or []:
            if not isinstance(it, dict):
                continue
            out.append({"vod_id": it.get("oneId") or "",
                        "vod_name": it.get("title") or "",
                        "vod_pic": it.get("horzPoster") or "",
                        "vod_remarks": it.get("episodeCount") or ""})
        return out

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        self._ensure()
        data = self._req(self.API + "/shortVideoTags" + self.query)
        classes = [{"type_id": str(t), "type_name": str(t)}
                   for t in (data.get("tags") or [])]
        return {"class": classes}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        self._ensure()
        ext = extend or {}
        subject = ext.get("cateId") or tid
        try:
            num = int(str(pg))
        except Exception:
            num = 1
        body = {"audience": "全部", "order": "最新", "page": num, "pageSize": 30,
                "searchWord": "", "subject": str(subject)}
        data = self._req(self.API + "/search" + self.query, body)
        items = self._items(data.get("data"))
        return {"list": items, "page": num,
                "pagecount": num if len(items) < 30 else num + 1,
                "limit": 30, "total": len(items)}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        self._ensure()
        result = []
        for vid in ids:
            vid = str(vid)
            url = ("%s/shortVideoDetail%s&oneId=%s&page=1&pageSize=1000"
                   "&userId=0&queryAll=true" % (self.API, self.query, vid))
            data = self._req(url)
            eps = []
            for it in (data.get("data") or []):
                if not isinstance(it, dict):
                    continue
                order = it.get("playOrder")
                clarity = json.dumps(it.get("videoClarityList") or [],
                                     ensure_ascii=False)
                val = base64.b64encode(clarity.encode("utf-8")).decode("ascii")
                eps.append("%s$%s" % (order, val))
            result.append({
                "vod_id": vid,
                "vod_name": data.get("title") or "",
                "vod_pic": data.get("vertPoster") or "",
                "vod_remarks": "短剧",
                "vod_content": data.get("description") or "",
                "vod_play_from": "短剧" if eps else "",
                "vod_play_url": "#".join(eps),
            })
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "")
        try:
            arr = json.loads(base64.b64decode(raw).decode("utf-8"))
        except Exception:
            raise RuntimeError("播放地址解码失败")
        urls = []
        for it in arr or []:
            if isinstance(it, dict):
                urls.append(it.get("name") or "")
                urls.append(it.get("url") or "")
        return {"parse": 0, "url": urls, "header": json.dumps(self.headers),
                "jx": "", "playUrl": ""}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        self._ensure()
        body = {"audience": "", "order": "", "page": 1, "pageSize": 30,
                "searchWord": str(key or "").strip(), "subject": ""}
        data = self._req(self.API + "/search" + self.query, body)
        items = self._items(data.get("data"))
        return {"list": items, "page": 1, "pagecount": 1, "limit": len(items) or 20,
                "total": len(items)}
