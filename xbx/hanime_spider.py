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
    """Hanime（hanime1.me），来源 jar/custom_spider.jar → com.github.catvod.spider.Hanime。"""

    BASE = "https://hanime1.me"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
    HEADERS = {"User-Agent": UA}
    DEFAULT_BY = "最新上市"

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
        if "=" in href:
            return href.split("=", 1)[1].split("&")[0]
        return href

    @staticmethod
    def _filter_opts(values):
        out = []
        seen = set()
        for v in values:
            v = _text(v)
            if v and v not in seen:
                seen.add(v)
                out.append({"n": v, "v": v})
        return out

    def _parse_cols(self, html):
        items = []
        for box in _select(html, "div.col-xs-6"):
            imgs = _select(box, "img")
            pic = _attr(imgs[1], "src") if len(imgs) > 1 else (_attr(imgs[0], "src") if imgs else "")
            ov = _select(box, "a.overlay")
            href = _attr(ov[0], "href") if ov else ""
            title = _select(box, "div.card-mobile-title")
            name = _text(title[0]) if title else ""
            if not href:
                continue
            items.append({"vod_id": self._vid(href), "vod_name": name, "vod_pic": pic,
                          "vod_remarks": ""})
        return items

    def _parse_links(self, html):
        items = []
        for a in _select(html, "a"):
            href = _attr(a, "href")
            if "watch" not in href:
                continue
            pic = ""
            name = ""
            for d in _select(a, "div"):
                im = _select(d, "img")
                if im and not pic:
                    pic = _attr(im[0], "src")
                if not name:
                    t = _text(d)
                    if t:
                        name = t
            if not name or "smart_display" in name:
                continue
            items.append({"vod_id": self._vid(href), "vod_name": name, "vod_pic": pic,
                          "vod_remarks": ""})
        return items

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        classes = []
        filters = {}
        # 排序选项：页面里 div.hentai-sort-options-wrapper 各块的文本
        sort_vals = []
        try:
            g = self._get(self.BASE + "/search?genre=" + quote("裏番"))
            for blk in _select(g, "div.hentai-sort-options-wrapper"):
                t = _text(blk)
                if t and len(t) <= 20:
                    sort_vals.append(t)
        except Exception:
            sort_vals = []
        sort_vals = sort_vals or [self.DEFAULT_BY]
        # 年份选项：#year 下的 option value
        year_vals = []
        try:
            for opt in _select(g, "option"):
                v = _attr(opt, "value")
                if v:
                    year_vals.append(v)
        except Exception:
            year_vals = []
        by_opts = self._filter_opts(sort_vals)
        if len(by_opts) > 1:
            by_opts.insert(0, {"n": "全部", "v": ""})
        year_opts = [{"n": "全部", "v": ""}] + self._filter_opts(year_vals)
        try:
            home = self._get(self.BASE)
        except Exception as e:
            raise RuntimeError("首页请求失败: %s" % e)
        for a in _select(home, "a.nav-item"):
            name = _text(a)
            if not name or name in ("新番預告", "H漫畫"):
                continue
            if any(c["type_id"] == name for c in classes):
                continue
            classes.append({"type_id": name, "type_name": name})
            filters[name] = [
                {"key": "by", "name": "排序", "value": by_opts},
                {"key": "year", "name": "年份", "value": year_opts},
            ]
        items = self._parse_links(home)
        return {"class": classes, "list": items, "filters": filters}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        ext = extend or {}
        by = ext.get("by") if ext.get("by") is not None else self.DEFAULT_BY
        year = ext.get("year") or ""
        url = "%s/search?genre=%s&page=%s&sort=%s&year=%s" % (
            self.BASE, quote(str(tid)), str(pg), quote(str(by)), quote(str(year)))
        html = self._get(url)
        items = self._parse_cols(html)
        if not items:
            items = self._parse_links(html)
        return {"list": items, "page": int(pg), "pagecount": int(pg),
                "limit": len(items) or 20, "total": len(items)}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        result = []
        for vid in ids:
            url = "%s/watch?v=%s" % (self.BASE, vid)
            html = self._get(url)
            desc = ""
            pic = ""
            play = ""
            name = ""
            m = re.search(r'<script[^>]*type\s*=\s*["\']application/ld\+json["\'][^>]*>(.*?)</script>',
                          html, re.I | re.S)
            if m:
                raw = m.group(1).strip()
                try:
                    data = json.loads(raw)
                    desc = data.get("description") or ""
                    th = data.get("thumbnailUrl")
                    if isinstance(th, list) and th:
                        pic = th[0]
                    elif isinstance(th, str):
                        pic = th
                    play = data.get("contentUrl") or ""
                    name = data.get("name") or ""
                except Exception:
                    pass
            if not name:
                m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
                name = _text(m.group(1)) if m else ""
            if not name:
                name = vid
            result.append({
                "vod_id": str(vid),
                "vod_name": name,
                "vod_pic": pic,
                "vod_remarks": "",
                "vod_content": desc,
                "vod_play_from": "Hanime1",
                "vod_play_url": "播放$" + play,
            })
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        return {"parse": 0, "url": str(id or ""), "header": json.dumps(self.HEADERS),
                "jx": "", "playUrl": ""}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        url = "%s/search?query=%s&genre=&sort=&year=&month=&duration=" % (
            self.BASE, quote(str(key or "")))
        html = self._get(url)
        items = self._parse_cols(html)
        return {"list": items, "page": 1, "pagecount": 1, "limit": len(items) or 20,
                "total": len(items)}
