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
    """DJ呦呦网（m.djuu.com 音乐/DJ），来源 jar/spider.jar → com.github.catvod.spider.Djuu。"""

    BASE = "https://m.djuu.com"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36")
    LOGO = "/static/mobile/images/play/logo.png"

    def __init__(self):
        self.net = None
        self._list = []

    def init(self, extend=None):
        self._list = []

    @property
    def headers(self):
        return {"User-Agent": self.UA, "Referer": self.BASE + "/"}

    def _pic(self, path):
        return self.BASE + path + "@Headers=" + json.dumps(self.headers)

    @staticmethod
    def _onclick(block):
        """onclick 里常含单引号，用引号配对的方式取整段属性值。"""
        m = re.search(r'onclick\s*=\s*"([^"]*)"', str(block or ""), re.I)
        if not m:
            m = re.search(r"onclick\s*=\s*'([^']*)'", str(block or ""), re.I)
        return m.group(1) if m else ""

    # ---------- 底层 ----------
    def _get(self, url):
        r = self.net.req(url, {"timeout": TIMEOUT, "headers": dict(self.headers)})
        if r.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (r.get("error"), url))
        code = r.get("code") or 0
        c = r.get("content")
        if isinstance(c, (bytes, bytearray)):
            c = bytes(c).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return c or ""

    def _post(self, url, fields):
        h = dict(self.headers)
        h["Content-Type"] = "application/x-www-form-urlencoded"
        body = "&".join("%s=%s" % (k, quote(str(v))) for k, v in fields.items())
        r = self.net.req(url, {"timeout": TIMEOUT, "headers": h, "method": "POST",
                               "body": body})
        if r.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (r.get("error"), url))
        code = r.get("code") or 0
        c = r.get("content")
        if isinstance(c, (bytes, bytearray)):
            c = bytes(c).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return c or ""

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        return {"class": [{"type_id": "djlist", "type_name": "曲库", "type_flag": "1"}],
                "filters": {}}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        tid = str(tid)
        self._list = []
        items = []
        try:
            num = int(str(pg))
        except Exception:
            num = 1
        if tid == "djlist":
            if num != 1:
                return {"list": [], "page": 1, "pagecount": 1, "limit": 0, "total": 0}
            html = self._get(self.BASE + "/djlist")
            for box in _select(html, "div.my-3 div.mb-2"):
                name = _select(box, "div.fs-5")
                img = _select(box, "img")
                onclick = self._onclick(name[0]) if name else ""
                vid = ""
                if "('" in onclick:
                    vid = onclick.split("('", 1)[1].split("')", 1)[0]
                    vid = vid.replace("1_1.html", "1_{pg}.html")
                items.append({"vod_tag": "folder", "vod_id": vid,
                              "vod_name": _text(name[0]) if name else "",
                              "vod_pic": self._pic(_attr(img[0], "src")) if img else ""})
        else:
            url = self.BASE + tid.replace("{pg}", str(num))
            html = self._get(url)
            album = _select(html, "div.fs-4")
            album_name = _text(album[0]) if album else ""
            for box in _select(html, "div#djuu-musiclist-djlist div.djuu-list-item"):
                spans = _select(box, "div.me-2 > span")
                name = _text(spans[0]) if spans else ""
                vid = _attr(box, "data-bs-id") or ""
                pic = self._pic(self.LOGO)
                self._list.append("%s$%s" % (name, vid))
                items.append({"vod_tag": "file",
                              "vod_id": "%s$$$%s$$$%s$$$%s" % (vid, name, pic, album_name),
                              "vod_name": name, "vod_pic": pic})
        return {"page": num, "pagecount": 2147483647, "limit": len(items),
                "total": 2147483647, "list": items}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        result = []
        for vid in ids:
            vid = str(vid)
            parts = vid.split("$$$")
            play = ""
            if self._list:
                play = "#".join(self._list)
            elif len(parts) > 1:
                play = "%s$%s" % (parts[1], parts[0])
            result.append({
                "vod_id": vid,
                "vod_name": parts[3] if self._list and len(parts) > 3
                            else (parts[1] if len(parts) > 1 else vid),
                "vod_pic": parts[2] if len(parts) > 2 else "",
                "vod_play_from": "DJ呦呦网",
                "vod_play_url": play,
            })
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        text = self._post(self.BASE + "/play/music", {"id": str(id or "")})
        try:
            url = ((json.loads(text).get("data") or {}).get("url")) or ""
        except Exception:
            raise RuntimeError("播放信息解析失败: %s" % id)
        return {"parse": 0, "url": url, "header": json.dumps(self.headers),
                "jx": "", "playUrl": ""}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        num = int(str(pg)) if str(pg).isdigit() else 1
        url = "%s/search?musicname=%s" % (self.BASE, quote(str(key or "")))
        if num != 1:
            url += "&page=%d" % num
        html = self._get(url)
        items = []
        pic = self._pic(self.LOGO)
        for box in _select(html, "div#djuu-musiclist-search div.djuu-list-item"):
            spans = _select(box, "div.me-2 > span")
            name = _text(spans[0]) if spans else ""
            vid = _attr(box, "data-bs-id") or ""
            items.append({"vod_tag": "file",
                          "vod_id": "%s$$$%s$$$%s$$$" % (vid, name, pic),
                          "vod_name": name, "vod_pic": pic, "vod_remarks": ""})
        return {"list": items, "page": num, "pagecount": num, "limit": len(items) or 20,
                "total": len(items)}
