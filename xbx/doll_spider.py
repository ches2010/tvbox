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
    """玩偶姐姐（hongkongdollvideo.com）。

    来源：jar/custom_spider.jar → com.github.catvod.spider.Doll（明文）。
    结构：
      · 首页 .menu 的 li > a（href 含站点域）→ 分类（type_id=去掉域名前缀的路径）
      · 首页/分类列表 div.video-item：a.video-title(href/text)、div.thumb > a > img@data-src、div.date
      · 分类第 1 页：base+str；其余：base+str+"/"+pg+".html"
      · 详情：meta og:image → 封面、og:title → 名；线路「玩偶姐姐」，播放值= base+id 本身
      · 播放：parse=1、url=str2、click=document.getElementById('player-wrapper').click()
      · 搜索：base+"search/"+关键词（可选 /page.html）
    """

    BASE = "https://hongkongdollvideo.com/"

    def __init__(self):
        self.net = None

    def init(self, extend=None):
        pass

    def _get(self, url):
        r = self.net.req(url, {"timeout": TIMEOUT, "headers": {}})
        if r.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (r.get("error"), url))
        code = r.get("code") or 0
        c = r.get("content")
        if isinstance(c, (bytes, bytearray)):
            c = bytes(c).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return c or ""

    def _parse_list(self, html):
        items = []
        for box in _select(html, "div.video-item"):
            a = _select(box, "a.video-title")
            if not a:
                continue
            href = _attr(a[0], "href").replace(self.BASE, "")
            img = _select(box, "div.thumb > a > img") or _select(box, "img")
            date = _select(box, "div.date")
            items.append({
                "vod_id": href,
                "vod_name": _text(a[0]),
                "vod_pic": _attr(img[0], "data-src") if img else "",
                "vod_remarks": _text(date[0]) if date else "",
            })
        return items

    def homeContent(self, filter):
        html = self._get(self.BASE)
        classes = []
        seen = set()
        for menu in _select(html, "ul.menu"):
            for a in _select(menu, "li > a"):
                href = _attr(a, "href")
                if self.BASE in href:
                    tid = href.replace(self.BASE, "")
                    if tid and tid not in seen:
                        seen.add(tid)
                        classes.append({"type_id": tid, "type_name": _text(a)})
        return {"class": classes, "list": self._parse_list(html)}

    def categoryContent(self, tid, pg, filter, extend):
        p = str(pg)
        url = (self.BASE + str(tid)) if p == "1" else ("%s%s/%s.html" % (self.BASE, tid, p))
        html = self._get(url)
        return {"list": self._parse_list(html), "page": int(p), "pagecount": int(p), "limit": 20}

    def detailContent(self, ids):
        result = []
        for vid in ids:
            html = self._get(self.BASE + str(vid))
            og = _select(html, 'meta[property="og:image"]') or _select(html, "meta")
            pic, name = "", ""
            for m in re.finditer(r'<meta[^>]+>', html, re.I):
                t = m.group(0)
                if 'property="og:image"' in t or "property='og:image'" in t:
                    pic = _attr(t, "content")
                if 'property="og:title"' in t or "property='og:title'" in t:
                    name = _attr(t, "content")
            result.append({
                "vod_id": str(vid),
                "vod_name": name,
                "vod_pic": pic,
                "vod_play_from": "玩偶姐姐",
                "vod_play_url": "播放$%s%s" % (self.BASE, vid),
            })
        return {"list": result}

    def playerContent(self, flag, id, vipFlags):
        return {"parse": 1, "url": str(id or ""), "jx": "", "playUrl": "",
                "click": "document.getElementById('player-wrapper').click()"}

    def searchContent(self, key, quick, pg="1"):
        url = self.BASE + "search/" + quote(str(key or ""))
        if str(pg or "1") != "1":
            url += "/%s.html" % pg
        html = self._get(url)
        return self.page(self._parse_list(html), int(str(pg or 1)), 20)

    def isVideoFormat(self, url):
        return ".m3u8" in str(url or "") and "afcdn.net" not in str(url or "")

    def manualVideoCheck(self):
        return True
