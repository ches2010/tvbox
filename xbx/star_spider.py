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
    """Star（histar.tv / ulivetv 接口），来源 jar/custom_spider.jar → com.github.catvod.spider.Star。

    站点为 Next.js：列表/搜索/筛选均走 __NEXT_DATA__ 或 JSON API。
    """

    BASE = "https://www.histar.tv/"
    FILTER_API = "https://aws.ulivetv.net/v3/web/api/filter"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
    HEADERS = {"User-Agent": UA, "Referer": BASE}
    CLASSES = [("movie", "电影"), ("drama", "电视剧"),
               ("animation", "动漫"), ("variety", "综艺")]

    def __init__(self):
        self.net = None
        self.build = ""

    def init(self, extend=None):
        self.build = ""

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

    def _post_json(self, url, obj):
        h = dict(self.HEADERS)
        h["Content-Type"] = "application/json"
        r = self.net.req(url, {"timeout": TIMEOUT, "headers": h, "method": "POST",
                               "body": json.dumps(obj, ensure_ascii=False)})
        if r.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (r.get("error"), url))
        code = r.get("code") or 0
        c = r.get("content")
        if isinstance(c, (bytes, bytearray)):
            c = bytes(c).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        text = c or ""
        try:
            return json.loads(text)
        except Exception:
            raise RuntimeError("JSON 解析失败: %s" % url)

    @staticmethod
    def _next_data(html):
        m = re.search(r'<script[^>]+id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>',
                      html, re.I | re.S)
        if not m:
            raise RuntimeError("未找到 __NEXT_DATA__")
        try:
            return json.loads(m.group(1))
        except Exception:
            raise RuntimeError("__NEXT_DATA__ 解析失败")

    def _build_id(self):
        if self.build:
            return self.build
        html = self._get(self.BASE)
        for m in re.finditer(r'<script[^>]+src=["\']([^"\']+)["\']', html, re.I):
            src = m.group(1)
            if "buildManifest.js" in src:
                parts = src.split("/")
                self.build = parts[3] if len(parts) > 3 else ""
                break
        return self.build

    @staticmethod
    def _items_from_json(obj):
        out = []
        for it in obj or []:
            if not isinstance(it, dict):
                continue
            name = it.get("name") or ""
            pic = it.get("img") or it.get("picurl") or ""
            out.append({"vod_id": str(it.get("id") or ""),
                        "vod_name": name,
                        "vod_pic": pic,
                        "vod_remarks": it.get("countStr") or ""})
        return out

    @staticmethod
    def _person_links(people):
        buf = []
        for p in people or []:
            if not isinstance(p, dict):
                continue
            name = p.get("name") or ""
            if not name:
                continue
            buf.append('[a=cr:{"id":"%s/{pg}","name":"%s"}/]%s[/a]'
                       % (name, name, name))
        return ",".join(buf)

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        classes = [{"type_id": t, "type_name": n} for t, n in self.CLASSES]
        filters = {}
        if filter:
            for t, _n in self.CLASSES:
                try:
                    html = self._get("%s%s/all/all/all" % (self.BASE, t))
                    data = self._next_data(html)
                    cond = (data.get("props", {}).get("pageProps", {})
                            .get("filterCondition") or {})
                    filters[t] = self._build_filters(cond)
                except Exception:
                    continue
        items = []
        try:
            home = self._get(self.BASE)
            data = self._next_data(home)
            cards = (data.get("props", {}).get("pageProps", {}).get("cards") or [])
            for card in cards:
                if (card or {}).get("name") == "电视直播":
                    continue
                items.extend(self._items_from_json(card.get("cards") or []))
        except Exception:
            items = []
        out = {"class": classes, "list": items}
        if filters:
            out["filters"] = filters
        return out

    @staticmethod
    def _build_filters(cond):
        defs = []
        labels = cond.get("label") or []
        vals = [{"n": "全部", "v": ""}]
        for lb in labels:
            if isinstance(lb, list) and lb:
                vals.append({"n": str(lb[0]), "v": str(lb[0])})
        defs.append({"key": "type", "name": "類型", "value": vals})
        vals = [{"n": "全部", "v": ""}]
        for c in (cond.get("country") or []):
            vals.append({"n": str(c), "v": str(c)})
        defs.append({"key": "area", "name": "地區", "value": vals})
        vals = [{"n": "全部", "v": ""}]
        years = [y for y in (cond.get("time") or []) if isinstance(y, int) and y >= 2010]
        for y in sorted(years, reverse=True):
            vals.append({"n": str(y), "v": str(y)})
        defs.append({"key": "year", "name": "年份", "value": vals})
        return defs

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        tid = str(tid)
        if tid.endswith("/{pg}"):
            return self.searchContent(tid.split("/")[0], True)
        ext = extend or {}
        body = {"chName": dict(self.CLASSES).get(tid, tid)}
        if ext.get("area"):
            body["country"] = ext.get("area")
        if ext.get("type"):
            body["label"] = ext.get("type")
        if ext.get("year"):
            try:
                body["startTime"] = int(ext.get("year"))
                body["endTime"] = int(ext.get("year"))
            except Exception:
                pass
        body["pageSize"] = 16
        body["page"] = int(str(pg))
        data = self._post_json(self.FILTER_API, body)
        lst = ((data.get("data") or {}).get("list") or [])
        items = self._items_from_json(lst)
        return {"list": items, "page": int(str(pg)), "pagecount": int(str(pg)) + 1,
                "limit": len(items) or 16, "total": len(items)}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        result = []
        for vid in ids:
            vid = str(vid)
            html = self._get(self.BASE + "vod/detail/" + vid)
            data = self._next_data(html)
            info = (data.get("props", {}).get("pageProps", {})
                    .get("collectionInfo") or {})
            groups = info.get("videosGroup") or []
            froms = []
            urls = []
            for g in groups:
                if not isinstance(g, dict):
                    continue
                eps = []
                for v in (g.get("videos") or []):
                    if not isinstance(v, dict):
                        continue
                    eps.append("%s$%s" % (v.get("eporder"), v.get("purl") or ""))
                if eps:
                    froms.append(str(g.get("name") or ""))
                    urls.append("#".join(eps))
            result.append({
                "vod_id": vid,
                "vod_name": info.get("name") or "",
                "vod_pic": info.get("picurl") or "",
                "vod_year": info.get("time") or "",
                "vod_area": info.get("country") or "",
                "vod_remarks": info.get("countStr") or "",
                "vod_actor": self._person_links(info.get("actor")),
                "vod_director": self._person_links(info.get("director")),
                "vod_content": info.get("desc") or "",
                "vod_play_from": "$$$".join(froms),
                "vod_play_url": "$$$".join(urls),
            })
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        return {"parse": 0, "url": str(id or ""), "header": json.dumps(self.HEADERS),
                "jx": "", "playUrl": ""}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        build = self._build_id()
        if not build:
            raise RuntimeError("未取得 buildManifest 版本号")
        url = "%s_next/data/%s/search.json?word=%s" % (
            self.BASE, build, quote(str(key or "")))
        data = self._get_json(url)
        items = self._items_from_json(data.get("pageProps", {}).get("initList") or [])
        return {"list": items, "page": 1, "pagecount": 1, "limit": len(items) or 20,
                "total": len(items)}

    def _get_json(self, url):
        text = self._get(url)
        try:
            return json.loads(text)
        except Exception:
            raise RuntimeError("JSON 解析失败: %s" % url)
