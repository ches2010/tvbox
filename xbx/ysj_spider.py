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
    """Ysj（dmmiku.com），来源 jar/custom_spider.jar → com.github.catvod.spider.Ysj。"""

    BASE = "https://www.dmmiku.com"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
    HEADERS = {"User-Agent": UA}

    def __init__(self):
        self.net = None

    def init(self, extend=None):
        pass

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
        parts = str(href or "").split("/")
        return parts[5] if len(parts) > 5 else ""

    def _parse_list(self, html, selector="li.vodlist_item"):
        items = []
        for box in _select(html, selector):
            a = _select(box, "a")
            if not a:
                continue
            href = _attr(a[0], "href")
            name = _attr(a[0], "title") or _text(a[0])
            pic = _attr(a[0], "data-original")
            if pic and not pic.startswith("http"):
                pic = self.BASE + pic
            remark = _select(box, "span.pic_text")
            items.append({"vod_id": self._vid(href), "vod_name": name,
                          "vod_pic": pic, "vod_remarks": _text(remark[0]) if remark else ""})
        return items

    @staticmethod
    def _filter(key, name, values):
        vals = []
        for v in values:
            v = _text(v)
            if not v:
                continue
            vals.append({"n": v, "v": v.replace("全部", "")})
        return {"key": key, "name": name, "value": vals}

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        html = self._get(self.BASE + "/index.php/vod/show/id/20.html")
        classes = []
        filters = {}
        defs = [
            self._filter("area", "地區", [_text(a) for a in _select(html, "div#hl03 a")]),
            self._filter("year", "年份", [_text(a) for a in _select(html, "div#hl04 a")]),
            self._filter("lang", "語言", [_text(a) for a in _select(html, "div#hl05 a")]),
            self._filter("letter", "字母", [_text(a) for a in _select(html, "div#hl06 a")]),
        ]
        for a in _select(html, "div#hl02 a"):
            href = _attr(a, "href")
            parts = href.split("/")
            tid = parts[5] if len(parts) > 5 else ""
            if ".html" in tid:
                tid = ""
            if any(c["type_id"] == tid for c in classes):
                continue
            classes.append({"type_id": tid, "type_name": _text(a).replace("BD", "")})
            filters[tid] = defs
        return {"class": classes, "list": self._parse_list(html), "filters": filters}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        ext = extend or {}
        url = self.BASE + "/index.php/vod/show"
        if ext.get("area"):
            url += "/area/" + str(ext.get("area"))
        if str(tid):
            url += "/class/" + str(tid)
        url += "/id/20"
        if ext.get("lang"):
            url += "/lang/" + str(ext.get("lang"))
        if ext.get("letter"):
            url += "/letter/" + str(ext.get("letter"))
        if ext.get("year"):
            url += "/year/" + str(ext.get("year"))
        if str(pg) != "1":
            url += "/page/" + str(pg)
        url += ".html"
        html = self._get(url)
        items = self._parse_list(html)
        return {"list": items, "page": int(str(pg)), "pagecount": int(str(pg)) + 1,
                "limit": len(items) or 20, "total": len(items)}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        result = []
        for vid in ids:
            vid = str(vid)
            html = self._get(self.BASE + "/index.php/vod/detail/id/" + vid)
            title = _select(html, "h2.title")
            pic_a = _select(html, "a.vodlist_thumb")
            pic = _attr(pic_a[0], "data-original") if pic_a else ""
            if pic and not pic.startswith("http"):
                pic = self.BASE + pic
            data = _select(html, "li.data")
            year = area = type_name = actor = director = ""
            if data:
                links = _select(data[0], "a")
                if len(links) > 0:
                    year = _text(links[0])
                if len(links) > 1:
                    area = _text(links[1])
                if len(links) > 2:
                    type_name = _text(links[2])
            if len(data) > 2:
                actor = _text(data[2]).replace("主演：", "")
            if len(data) > 3:
                director = _text(data[3]).replace("导演：", "")
            desc = _select(html, "div.content_desc > span")
            froms, urls = [], []
            tabs = _select(html, "div.play_source_tab > a")
            lists = _select(html, "ul.content_playlist")
            for i in range(min(len(tabs), len(lists))):
                fname = _attr(tabs[i], "alt") or ("线路%d" % (i + 1))
                eps = []
                for a in _select(lists[i], "a"):
                    href = _attr(a, "href").replace("/index.php/vod/play/id/", "")
                    eps.append("%s$%s" % (_text(a) or "播放", href))
                if eps:
                    froms.append(fname)
                    urls.append("#".join(eps))
            result.append({
                "vod_id": vid,
                "vod_name": _text(title[0]) if title else vid,
                "vod_pic": pic,
                "vod_year": year,
                "vod_area": area,
                "vod_actor": actor,
                "vod_director": director,
                "type_name": type_name,
                "vod_content": _text(desc[0]) if desc else "",
                "vod_play_from": "$$$".join(froms),
                "vod_play_url": "$$$".join(urls),
            })
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        url = self.BASE + "/index.php/vod/play/id/" + str(id or "").lstrip("/")
        return {"parse": 1, "url": url, "header": json.dumps(self.HEADERS),
                "jx": "", "playUrl": ""}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        url = "%s/index.php/vod/search.html?wd=%s&submit=" % (
            self.BASE, quote(str(key or "")))
        html = self._get(url)
        if "很抱歉，暂无相关视频" in html:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 20, "total": 0}
        items = self._parse_list(html, "li.searchlist_item")
        return {"list": items, "page": 1, "pagecount": 1, "limit": len(items) or 20,
                "total": len(items)}
