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
    """豆瓣（frodo/api.douban.com 接口），来源 jar/custom_spider.jar → com.github.catvod.spider.Douban。

    jar 只实现 homeContent / categoryContent（列表类数据源），没有 detail/player/search；
    init(extend) 可传入自定义 filters JSON（对应 jar 的 init(context, str) → this.a）。
    """

    UA = ("Mozilla/5.0 (Windows NT 6.1; WOW64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/53.0.2785.143 Safari/537.36 "
          "MicroMessenger/7.0.9.501 NetType/WIFI MiniProgramEnv/Windows WindowsWechat")
    API = "https://frodo.douban.com/api/v2"
    KEY = "0ac44ae016490db2204ce0a042db2916"
    PIC_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
    CLASSES = [("hot_gaia", "热门电影"), ("tv_hot", "热播剧集"), ("show_hot", "热播综艺"),
               ("movie", "电影筛选"), ("tv", "电视筛选"), ("rank_list_movie", "电影榜单"),
               ("rank_list_tv", "电视剧榜单")]

    def __init__(self):
        self.net = None
        self.extend = ""

    def init(self, extend=None):
        self.extend = str(extend or "")

    @property
    def headers(self):
        return {
            "Referer": "https://servicewechat.com/wx2f9b06c1de1ccfca/84/page-frame.html",
            "User-Agent": self.UA,
        }

    # ---------- 底层 ----------
    def _get(self, url):
        r = self.net.req(url, {"timeout": TIMEOUT, "headers": self.headers})
        if r.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (r.get("error"), url))
        code = r.get("code") or 0
        c = r.get("content")
        if isinstance(c, (bytes, bytearray)):
            c = bytes(c).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return c or ""

    def _get_json(self, url):
        text = self._get(url)
        try:
            return json.loads(text)
        except Exception:
            raise RuntimeError("JSON 解析失败: %s" % url)

    def _items(self, arr):
        out = []
        for it in arr or []:
            if not isinstance(it, dict):
                continue
            pic = ""
            try:
                pic = it["pic"].get("normal") or ""
            except Exception:
                pic = ""
            if pic:
                pic = pic + "@Referer=https://api.douban.com/@User-Agent=" + self.PIC_UA
            remarks = ""
            try:
                remarks = "评分：" + str(it["rating"].get("value"))
            except Exception:
                remarks = ""
            out.append({"vod_id": "msearch:" + str(it.get("id") or ""),
                        "vod_name": it.get("title") or "",
                        "vod_pic": pic,
                        "vod_remarks": remarks})
        return out

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        classes = [{"type_id": t, "type_name": n} for t, n in self.CLASSES]
        url = ("http://api.douban.com/api/v2/subject_collection/"
               "subject_real_time_hotest/items?apikey=" + self.KEY)
        data = self._get_json(url)
        items = self._items(data.get("subject_collection_items"))
        filters = {}
        if filter and self.extend.strip():
            try:
                data2 = json.loads(self.extend)
                if isinstance(data2, dict):
                    filters = data2
            except Exception:
                filters = {}
        if filters:
            return {"class": classes, "list": items, "filters": filters}
        return {"class": classes, "list": items}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        ext = extend or {}
        try:
            start = (int(str(pg)) - 1) * 20
        except Exception:
            start = 0
        sort = ext.get("sort") if ext.get("sort") is not None else "T"
        tags = ",".join(str(v) for k, v in ext.items() if k != "sort" and v)
        enc_tags = quote(tags)
        key = "items"
        if tid == "rank_list_movie":
            name = ext.get("榜单") or "movie_real_time_hotest"
            url = "%s/subject_collection/%s/items?apikey=%s&start=%d&count=20" % (
                self.API, name, self.KEY, start)
            key = "subject_collection_items"
        elif tid == "tv_hot":
            name = ext.get("type") or "tv_hot"
            url = "%s/subject_collection/%s/items?apikey=%s&start=%d&count=20" % (
                self.API, name, self.KEY, start)
            key = "subject_collection_items"
        elif tid == "show_hot":
            name = ext.get("type") or "show_hot"
            url = "%s/subject_collection/%s/items?apikey=%s&start=%d&count=20" % (
                self.API, name, self.KEY, start)
            key = "subject_collection_items"
        elif tid == "hot_gaia":
            area = ext.get("area") or "全部"
            srt = ext.get("sort") or "recommend"
            url = ("%s/movie/hot_gaia?apikey=%s&sort=%s&area=%s&start=%d&count=20"
                   % (self.API, self.KEY, quote(str(srt)), quote(str(area)), start))
        elif tid == "tv":
            url = ("%s/tv/recommend?apikey=%s&sort=%s&tags=%s&start=%d&count=20"
                   % (self.API, self.KEY, quote(str(sort)), enc_tags, start))
        elif tid == "rank_list_tv":
            name = ext.get("榜单") or "tv_real_time_hotest"
            url = "%s/subject_collection/%s/items?apikey=%s&start=%d&count=20" % (
                self.API, name, self.KEY, start)
            key = "subject_collection_items"
        else:
            url = ("%s/movie/recommend?apikey=%s&sort=%s&tags=%s&start=%d&count=20"
                   % (self.API, self.KEY, quote(str(sort)), enc_tags, start))
        data = self._get_json(url)
        items = self._items(data.get(key))
        return {"list": items, "page": int(str(pg) or 1), "pagecount": 9999,
                "limit": 20, "total": 99999}

    # ---------- 详情 / 播放 / 搜索 ----------
    def detailContent(self, ids):
        raise RuntimeError("Douban 原 jar 未实现详情接口（仅列表数据源）")

    def playerContent(self, flag, id, vipFlags):
        raise RuntimeError("Douban 原 jar 未实现播放接口")

    def searchContent(self, key, quick, pg="1"):
        return {"list": [], "page": 1, "pagecount": 1, "limit": 20, "total": 0}
