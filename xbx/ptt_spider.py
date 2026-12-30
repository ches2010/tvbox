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
    """PTT（ptt.red），来源 jar/custom_spider.jar → com.github.catvod.spider.PTT。

    init(extend) 可传入 filters JSON 字符串（对应 jar 的 init(context, str) → this.b）。
    """

    BASE = "https://ptt.red/"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
    HEADERS = {"User-Agent": UA,
               "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7"}

    def __init__(self):
        self.net = None
        self.extend = ""

    def init(self, extend=None):
        self.extend = str(extend or "")

    # ---------- 底层 ----------
    def _get(self, url):
        r = self.net.req(url, {"timeout": TIMEOUT, "headers": dict(self.HEADERS)})
        if r.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (r.get("error"), url))
        code = r.get("code") or 0
        c = r.get("content")
        if isinstance(c, (bytes, bytearray)):
            c = bytes(c).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return c or ""

    @staticmethod
    def _vid(href):
        href = str(href or "")
        if href.startswith("/v/") or href.startswith("/p/"):
            return href[3:]
        return href.lstrip("/")

    def _parse_cards(self, html):
        items = []
        for box in _select(html, "div.card > div.embed-responsive"):
            a = _select(box, "a")
            if not a:
                continue
            href = _attr(a[0], "href")
            img = _select(a[0], "img")
            name = _attr(img[0], "alt") if img else ""
            pic = _attr(img[0], "src") if img else ""
            if pic and not pic.startswith("http"):
                pic = self.BASE + pic.lstrip("/")
            badge = _select(box, "span.badge.badge-success")
            remarks = _text(badge[0]) if badge else ""
            if not name:
                continue
            items.append({"vod_id": self._vid(href), "vod_name": name, "vod_pic": pic,
                          "vod_remarks": remarks})
        return items

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        html = self._get(self.BASE)
        classes = []
        for a in _select(html, "li > a.px-2.px-sm-3.py-2.nav-link"):
            href = _attr(a, "href")
            tid = href.replace("/p/", "").strip("/")
            if not tid:
                continue
            if any(c["type_id"] == tid for c in classes):
                continue
            classes.append({"type_id": tid, "type_name": _text(a)})
        filters = {}
        if self.extend.strip():
            try:
                data = json.loads(self.extend)
                if isinstance(data, dict):
                    filters = data
            except Exception:
                filters = {}
        if filters:
            return {"class": classes, "filters": filters}
        return {"class": classes}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        ext = extend or {}
        url = self.BASE + "p/" + str(tid)
        if ext.get("c"):
            url += "/c/" + str(ext.get("c"))
        params = []
        if ext.get("area"):
            params.append("area_id=" + quote(str(ext.get("area"))))
        if ext.get("year"):
            params.append("year=" + quote(str(ext.get("year"))))
        if ext.get("sort"):
            params.append("sort=" + quote(str(ext.get("sort"))))
        params.append("page=" + str(pg))
        url += "?" + "&".join(params)
        html = self._get(url)
        items = self._parse_cards(html)
        return {"list": items, "page": int(pg), "pagecount": int(pg) + 1,
                "limit": len(items) or 20, "total": len(items)}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        result = []
        for vid in ids:
            vid = str(vid)
            html = self._get("%s%s/1" % (self.BASE, vid))
            froms = []
            src_keys = []
            for a in _select(html, "ul#w1 > li > a"):
                href = _attr(a, "href")
                parts = href.split("/")
                key = parts[3] if len(parts) > 3 else ""
                title = _attr(a, "title") or _text(a)
                if key:
                    froms.append(title or key)
                    src_keys.append(key)
            seqs = _select(html, "div > a.seq.border")
            play_urls = []
            for key in src_keys:
                eps = []
                for a in seqs:
                    href = _attr(a, "href")
                    parts = href.split("/")
                    seg = parts[2] if len(parts) > 2 else "1"
                    eps.append("%s$%s/%s/%s" % (_text(a) or "1", vid, seg, key))
                if not eps:
                    eps.append("1$%s/1/%s" % (vid, key))
                play_urls.append("#".join(eps))
            m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.I | re.S)
            name = _text(m.group(1)) if m else vid
            result.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_play_from": "$$$".join(froms),
                "vod_play_url": "$$$".join(play_urls),
            })
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        html = self._get(self.BASE + str(id or "").lstrip("/"))
        m = re.search(r'contentUrl"\s*:\s*"(.*?)"', html)
        if not m:
            return {"msg": "未找到播放地址（contentUrl）", "parse": 0, "url": ""}
        url = m.group(1).replace("\\", "")
        return {"parse": 0, "url": url, "header": json.dumps(self.HEADERS),
                "jx": "", "playUrl": ""}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        url = "%sq/%s?page=%s" % (self.BASE, quote(str(key or "")), str(pg or 1))
        html = self._get(url)
        items = self._parse_cards(html)
        try:
            num = int(str(pg))
        except Exception:
            num = 1
        return {"list": items, "page": num, "pagecount": num + 1,
                "limit": len(items) or 20, "total": len(items)}
