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
    """Dm84 动漫（dm84.tv）。

    来源：jar/custom_spider.jar → com.github.catvod.spider.Dm84（普通反编译，字符串明文）。
    站点 dm84.tv，HTML 结构：
      · 导航 ul.nav_row > li > a（href 以 /list 开头）
      · 分类 /show-{tid}--{by}-{type}--{year}-{page}.html
      · 列表 div.item → a.title(href/text) / a.cover@data-bg / span.desc
      · 详情 /v/{id}：h1.v_title、p.v_desc>span.desc、各种 og/video meta
      · 播放：ul.tab_control > li（线路名）与 ul.play_list（各线路下 a 列表，href 为播放页相对路径）
      · 播放解析：GET BASE + href 取 iframe@src（parse=1）
      · 搜索 /s----------.html?wd={key}

    站点在沙箱内未验证可达，需 App 实测。
    """

    BASE = "https://dm84.tv"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
    HEADERS = {
        "User-Agent": UA,
        "Accept": ("text/html,application/xhtml+xml,application/xml;q=0.9,"
                   "image/avif,image/webp,image/apng,*/*;q=0.8,"
                   "application/signed-exchange;v=b3;q=0.7"),
    }

    def __init__(self):
        self.net = None

    def init(self, extend=None):
        pass

    # ---------- 底层 ----------
    def _get(self, url):
        r = self.net.req(url, {"timeout": TIMEOUT, "headers": self.HEADERS})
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
        if "/v/" in href:
            return href.split("/v/", 1)[1].split("/")[0].split(".html")[0]
        parts = [p for p in href.split("/") if p]
        return parts[-1].split(".html")[0] if parts else ""

    @staticmethod
    def _meta(html, name):
        m = re.search(r'<meta[^>]+name=["\']%s["\'][^>]*content=["\']([^"\']*)["\']' % re.escape(name), html, re.I)
        if not m:
            m = re.search(r'<meta[^>]+content=["\']([^"\']*)["\'][^>]*name=["\']%s["\']' % re.escape(name), html, re.I)
        return m.group(1) if m else ""

    @staticmethod
    def _meta_prop(html, prop):
        m = re.search(r'<meta[^>]+property=["\']%s["\'][^>]*content=["\']([^"\']*)["\']' % re.escape(prop), html, re.I)
        if not m:
            m = re.search(r'<meta[^>]+content=["\']([^"\']*)["\'][^>]*property=["\']%s["\']' % re.escape(prop), html, re.I)
        return m.group(1) if m else ""

    def _parse_list(self, html):
        items = []
        for box in _select(html, "div.item"):
            a = _select(box, "a.title")
            if not a:
                continue
            href = _attr(a[0], "href")
            name = _text(a[0])
            cover = _select(box, "a.cover")
            pic = _attr(cover[0], "data-bg") if cover else ""
            desc = _select(box, "span.desc")
            remarks = _text(desc[0]) if desc else ""
            if not href:
                continue
            items.append({"vod_id": self._vid(href), "vod_name": name, "vod_pic": pic, "vod_remarks": remarks})
        return items

    @staticmethod
    def _mkdir_filter(key, name, opts):
        vals = []
        for o in opts:
            t = _text(o)
            v = t
            if key == "by":
                v = t.replace("按时间", "time").replace("按人气", "hits").replace("按评分", "score")
            vals.append({"n": t.replace("按", ""), "v": v})
        return {"key": key, "name": name, "value": vals}

    # ---------- 首页 ----------
    def homeContent(self, filter):
        html = self._get(self.BASE)
        classes = []
        seen = set()
        for a in _select(html, "ul.nav_row > li > a"):
            href = _attr(a, "href")
            if not href.startswith("/list"):
                continue
            name = _text(a)[:2]
            tid = href.split("-")[1][:1]
            if tid in seen:
                continue
            seen.add(tid)
            classes.append({"type_id": tid, "type_name": name})
        filters = {}
        last_html = ""
        for c in classes:
            try:
                lh = self._get(self.BASE + "/list-%s.html" % c["type_id"])
            except Exception:
                continue
            last_html = lh
            divs = _select(lh, "ul.list_filter > li > div")
            if len(divs) >= 3:
                filters[c["type_id"]] = [
                    self._mkdir_filter("type", "類型", _select(divs[0], "a")),
                    self._mkdir_filter("year", "時間", _select(divs[1], "a")),
                    self._mkdir_filter("by", "排序", _select(divs[2], "a")),
                ]
        lst = self._parse_list(last_html) if last_html else []
        return {"class": classes, "list": lst, "filters": filters}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        ext = extend or {}
        by = ext.get("by") or "time"
        typ = ext.get("type") or ""
        year = ext.get("year") or ""
        url = "%s/show-%s--%s-%s--%s-%s.html" % (self.BASE, tid, by, quote(str(typ)), year, pg)
        html = self._get(url)
        items = self._parse_list(html)
        return {"list": items, "page": int(pg), "pagecount": int(pg), "limit": len(items) or 20, "total": len(items)}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        result = []
        for vid in ids:
            url = "%s/v/%s" % (self.BASE, vid)
            html = self._get(url)
            name = _text(_select(html, "h1.v_title")[0]) if _select(html, "h1.v_title") else ""
            desc_s = _select(html, "p.v_desc > span.desc")
            remarks = _text(desc_s[0]) if desc_s else ""
            play_from, play_url = [], []
            tabs = _select(html, "ul.tab_control > li")
            lists = _select(html, "ul.play_list")
            for i in range(min(len(tabs), len(lists))):
                fname = _text(tabs[i])
                eps = []
                for a in _select(lists[i], "a"):
                    href = _attr(a, "href")
                    ename = _text(a)
                    if href:
                        eps.append("%s$%s" % (ename or "播放", href))
                if eps:
                    play_from.append(fname or ("线路%d" % (len(play_from) + 1)))
                    play_url.append("#".join(eps))
            result.append({
                "vod_id": str(vid),
                "vod_name": name,
                "vod_pic": self._meta_prop(html, "og:image"),
                "vod_remarks": remarks,
                "type_name": self._meta(html, "og:video:class"),
                "vod_year": self._meta(html, "og:video:release_date"),
                "vod_area": self._meta(html, "og:video:area"),
                "vod_actor": self._meta(html, "og:video:actor"),
                "vod_director": self._meta(html, "og:video:director"),
                "vod_content": self._meta_prop(html, "og:description"),
                "vod_play_from": "$$$".join(play_from),
                "vod_play_url": "$$$".join(play_url),
            })
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        url = self.BASE + str(id or "")
        try:
            html = self._get(url)
            ifr = _select(html, "iframe")
            src = _attr(ifr[0], "src") if ifr else ""
        except Exception:
            src = ""
        return {"parse": 1, "url": src or url, "header": json.dumps(self.HEADERS), "jx": "", "playUrl": ""}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        url = "%s/s----------.html?wd=%s" % (self.BASE, quote(str(key or "")))
        html = self._get(url)
        items = self._parse_list(html)
        return self.page(items, int(str(pg or 1)), 20)
