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
    tok = str(tok or "").strip()
    if not tok:
        return []
    m = re.match(r"^([a-zA-Z][a-zA-Z0-9]*)?(#([\w-]+))?(\.([\w-]+))?(\[([\w-]+)\^=([^\]]+)\])?$", tok)
    if not m:
        return []
    tag, _h, idd, _d, cls, _b, attr_name, attr_val = m.groups()
    tag = tag or "[a-zA-Z][a-zA-Z0-9]*"
    out = []
    for mm in re.finditer(r"<(" + tag + r")\b([^>]*)>", str(html or ""), re.I):
        if idd and _attr(mm.group(0), "id") != idd:
            continue
        if cls and cls not in _attr(mm.group(0), "class").split():
            continue
        if attr_name and not _attr(mm.group(0), attr_name).startswith(attr_val):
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
    """Ikanbot — v.ikanbot.com，影视聚合站（榜单/片单/搜索 + getResN 播放接口）。

    来源：jar/XYQ.jar → com.github.catvod.spider.Ikanbot（反编译完整）。
    - 站点根默认 https://v.ikanbot.com，ext 非空时覆盖；
      请求头：手机 WebView UA（Android 13 / Chrome 116）+ Referer = 站点根；
      封面地址后拼 @Headers={"User-Agent": <Edge/110 UA>}；
    - homeContent：固定分类「电影&剧集&榜单&片单」
      →「hot/index-movie-热门&hot/index-tv-热门&billboard&kanlist/全部」，
      含「片单」的分类带 type_flag=2，filters 用 Java 内置 JSON
      （kanlist/全部、billboard、hot/index-movie-热门、hot/index-tv-热门 四组）；
    - categoryContent：
        · tid 含 kanlist → 站点 + /<tid>-p-<页码>.html，条目 `div.reslut-list div.media`
          （标题 h5、封面 img@data-src、vod_tag=folder、vod_id=href）；
        · tid 含 article → 站点 + <tid>（完整路径）；
        · 其它且页码≠1 → /<tid>-p-<页码>.html；tid 含 billboard/article 时非首页直接返回空；
        · 普通条目 `div.v-list div.item`（回落 `div#video-list div.item`）：
          标题 `.title`、封面 img@data-src、vod_tag=file、vod_id = href$$$标题$$$封面；
    - homeVideoContent：首页 `body div.v-list` → 每个里的 `div.item`，字段同上；
    - searchContent：站点 + /search?q=<关键词>（页码≠1 时追加 &p=<页码>），
      条目 `body .media`：标题 `.title-text`（去掉结尾的「 数字年份」）、封面 img@data-src、
      副标题 `span.label`、vod_tag=file；
    - detailContent：vod_id 是「href$$$名称$$$封面」三段式；
      先抓详情页取三个隐藏输入 current_id / mtype / e_token，
      再调 /api/getResN?videoId=<current_id>&mtype=<mtype>&token=<e_token>，
      从 data.resData 拼线路与剧集；年份/地区/演员取 `div.detail > .year/.country/.celebrity`；
    - playerContent：原样交出播放值，parse=0，header 带 Edge/110 UA。
    """

    SITE_DEFAULT = "https://v.ikanbot.com"
    UA = ("Mozilla/5.0 (Linux; Android 13; V2049A Build/TP1A.220624.014; wv) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36")
    IMG_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/110.0.0.0 Safari/537.36 Edg/110.0.1587.57")
    CLASS_NAMES = "电影&剧集&榜单&片单".split("&")
    CLASS_IDS = "hot/index-movie-热门&hot/index-tv-热门&billboard&kanlist/全部".split("&")
    FILTERS = {
        "kanlist/全部": [{"name": "分类", "key": "cateId", "value": [
            {"v": "", "n": "全部"}, {"v": "kanlist/剧情", "n": "剧情"}, {"v": "kanlist/情感", "n": "情感"},
            {"v": "kanlist/治愈", "n": "治愈"}, {"v": "kanlist/爱情", "n": "爱情"},
            {"v": "kanlist/颁奖", "n": "颁奖"}, {"v": "kanlist/喜剧", "n": "喜剧"},
            {"v": "kanlist/获奖", "n": "获奖"}, {"v": "kanlist/科幻", "n": "科幻"},
            {"v": "kanlist/漫威", "n": "漫威"}, {"v": "kanlist/甜蜜", "n": "甜蜜"},
            {"v": "kanlist/悬疑", "n": "悬疑"}, {"v": "kanlist/励志", "n": "励志"},
            {"v": "kanlist/烧脑", "n": "烧脑"}, {"v": "kanlist/友情", "n": "友情"}]}],
        "billboard": [],
        "hot/index-movie-热门": [{"name": "分类", "key": "cateId", "value": [
            {"v": "", "n": "全部"}, {"v": "hot/index-movie-最新", "n": "最新"},
            {"v": "hot/index-movie-经典", "n": "经典"}, {"v": "hot/index-movie-豆瓣高分", "n": "豆瓣高分"},
            {"v": "hot/index-movie-冷门佳片", "n": "冷门佳片"}, {"v": "hot/index-movie-华语", "n": "华语"},
            {"v": "hot/index-movie-欧美", "n": "欧美"}, {"v": "hot/index-movie-韩国", "n": "韩国"},
            {"v": "hot/index-movie-日本", "n": "日本"}, {"v": "hot/index-movie-动作", "n": "动作"},
            {"v": "hot/index-movie-喜剧", "n": "喜剧"}, {"v": "hot/index-movie-爱情", "n": "爱情"},
            {"v": "hot/index-movie-科幻", "n": "科幻"}, {"v": "hot/index-movie-悬疑", "n": "悬疑"},
            {"v": "hot/index-movie-恐怖", "n": "恐怖"}, {"v": "hot/index-movie-成长", "n": "成长"},
            {"v": "hot/index-movie-豆瓣top250", "n": "豆瓣top250"}]}],
        "hot/index-tv-热门": [{"name": "分类", "key": "cateId", "value": [
            {"v": "", "n": "全部"}, {"v": "hot/index-tv-美剧", "n": "美剧"},
            {"v": "hot/index-tv-英剧", "n": "英剧"}, {"v": "hot/index-tv-韩剧", "n": "韩剧"},
            {"v": "hot/index-tv-日剧", "n": "日剧"}, {"v": "hot/index-tv-国产剧", "n": "国产剧"},
            {"v": "hot/index-tv-港剧", "n": "港剧"}, {"v": "hot/index-tv-日本动画", "n": "日本动画"},
            {"v": "hot/index-tv-综艺", "n": "综艺"}, {"v": "hot/index-tv-纪录片", "n": "纪录片"}]}],
    }
    MAX_PAGE = 2147483647

    def __init__(self):
        self.net = None
        self.site = self.SITE_DEFAULT

    def init(self, extend=""):
        ext = str(extend or "").strip()
        if ext.startswith("http"):
            self.site = ext.rstrip("/")

    def _headers(self):
        return {"User-Agent": self.UA, "Referer": self.site}

    def _get(self, url, headers=None):
        resp = self.net.req(url, {"timeout": TIMEOUT, "headers": dict(headers or self._headers())})
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp["error"], url))
        if (resp.get("code") or 0) >= 400:
            raise RuntimeError("HTTP %s: %s" % (resp.get("code"), url))
        return resp.get("content") or ""

    @staticmethod
    def _img(url):
        if not url:
            return ""
        return url + "@Headers=" + json.dumps({"User-Agent": Spider.IMG_UA}, ensure_ascii=False)

    @staticmethod
    def _clean_title(text):
        return re.sub(r"\s\d{4}$", "", _text(text)).strip()

    def _file_item(self, href, title, pic, tag="file", remark=""):
        return {"vod_id": "%s$$$%s$$$%s" % (href, title, pic), "vod_name": title,
                "vod_pic": pic, "vod_tag": tag, "vod_remarks": remark}

    # ================= 入口：分类 =================
    def homeContent(self, filter):
        classes = []
        for i, n in zip(self.CLASS_IDS, self.CLASS_NAMES):
            c = {"type_id": i, "type_name": n}
            if "片单" in n:
                c["type_flag"] = "2"
            classes.append(c)
        result = {"class": classes, "filters": self.FILTERS}
        if not filter:
            result.pop("filters", None)
        return result

    def categoryContent(self, tid, pg, filter, extend):
        n = int(str(pg or 1))
        tid = str(tid)
        if "kanlist" in tid:
            url = "%s/%s-p-%d.html" % (self.site, tid, n)
        elif "article" in tid:
            url = self.site + tid
        else:
            if n != 1:
                if "billboard" in tid or "article" in tid:
                    return {"list": [], "page": n, "pagecount": 1, "limit": 0, "total": 0}
                url = "%s/%s-p-%d.html" % (self.site, tid, n)
            else:
                url = "%s/%s.html" % (self.site, tid)
        ex = extend if isinstance(extend, dict) else {}
        for k, v in ex.items():
            if str(v):
                url = url.replace("{" + str(k) + "}", str(v))
        url = re.sub(r"\\{cateId\\}", tid, url)
        html = self._get(url)
        items = []
        if "kanlist" in tid:
            for box in _select(html, "div.reslut-list div.media"):
                links = _select(box, "a")
                if not links:
                    continue
                href = _attr(links[0], "href")
                if not href:
                    continue
                h5 = _select(box, "h5")
                img = _select(box, "img")
                items.append(self._file_item(href, _text(h5[0]) if h5 else _text(links[0]),
                                             self._img(_attr(img[0], "data-src")) if img else "", "folder"))
        else:
            boxes = _select(html, "div.v-list div.item") or _select(html, "div#video-list div.item")
            for box in boxes:
                links = _select(box, "a")
                if not links:
                    continue
                href = _attr(links[0], "href")
                if not href:
                    continue
                title_blocks = _select(box, ".title") or _select(box, "p")
                img = _select(box, "img")
                items.append(self._file_item(href, _text(title_blocks[0]) if title_blocks else _text(links[0]),
                                             self._img(_attr(img[0], "data-src")) if img else ""))
        return {"list": items, "page": n, "pagecount": self.MAX_PAGE,
                "limit": len(items), "total": self.MAX_PAGE}

    # ================= 入口：首页推荐 =================
    def homeVideoContent(self):
        html = self._get(self.site + "/")
        items = []
        for block in _select(html, "body div.v-list"):
            for box in _select(block, "div.item"):
                links = _select(box, "a")
                if not links:
                    continue
                href = _attr(links[0], "href")
                if not href:
                    continue
                p = _select(box, "p")
                img = _select(box, "img")
                items.append(self._file_item(href, _text(p[0]) if p else _text(links[0]),
                                             self._img(_attr(img[0], "data-src")) if img else ""))
        return {"list": items}

    # ================= 入口：搜索 =================
    def searchContent(self, key, quick, pg="1"):
        wd = str(key or "").strip()
        n = int(str(pg or 1))
        if not wd:
            return {"list": [], "page": n, "pagecount": n, "limit": 0}
        url = "%s/search?q=%s" % (self.site, quote(wd))
        if n != 1:
            url += "&p=%d" % n
        html = self._get(url)
        items = []
        for box in _select(html, "body .media"):
            links = _select(box, "a")
            if not links:
                continue
            href = _attr(links[0], "href")
            if not href:
                continue
            title_blocks = _select(box, ".title-text")
            img = _select(box, "img")
            label = _select(box, "span.label")
            items.append(self._file_item(href, self._clean_title(title_blocks[0]) if title_blocks else _text(links[0]),
                                         self._img(_attr(img[0], "data-src")) if img else "",
                                         "file", _text(label[0]) if label else ""))
        return self.page(items, n, 20)

    # ================= 入口：详情 =================
    @staticmethod
    def _hidden(html, name):
        m = re.search(r'id="%s"\s+value="([^"]*)"' % re.escape(name), html)
        return m.group(1) if m else ""

    def detailContent(self, ids):
        result = []
        for vid in ids:
            parts = str(vid).split("$$$")
            href = parts[0] if parts else ""
            name = parts[1] if len(parts) > 1 else ""
            pic = parts[2] if len(parts) > 2 else ""
            url = self.site + href if href.startswith("/") else href
            html = self._get(url)
            current_id = self._hidden(html, "current_id")
            mtype = self._hidden(html, "mtype")
            e_token = self._hidden(html, "e_token")
            year = _text((_select(html, "div.detail > .year") or [""])[0])
            area = _text((_select(html, "div.detail > .country") or [""])[0])
            actor = _text((_select(html, "div.detail > .celebrity") or [""])[0])
            vod = {"vod_id": vid, "vod_name": name, "vod_pic": pic,
                   "vod_year": year, "vod_area": area, "vod_actor": actor,
                   "vod_content": "", "type_name": "", "vod_remarks": "", "vod_director": "",
                   "vod_play_from": "", "vod_play_url": ""}
            froms, urls = [], []
            if current_id:
                api = "%s/api/getResN?videoId=%s&mtype=%s&token=%s" % (self.site, quote(current_id),
                                                                       quote(mtype), quote(e_token))
                try:
                    data = json.loads(self._get(api, {"User-Agent": self.UA, "Referer": url,
                                                      "Accept": "*/*", "X-Requested-With": "XMLHttpRequest"}))
                    res = ((data.get("data") or {}).get("resData")) or []
                    if isinstance(res, dict):
                        res = [res]
                    for i, line in enumerate(res):
                        if not isinstance(line, dict):
                            continue
                        flag = str(line.get("flag") or ("线路%d" % (i + 1)))
                        raw = str(line.get("url") or "")
                        if not raw:
                            continue
                        eps = [x for x in re.split(r"[#]", raw) if x.strip()]
                        names, values = [], []
                        for ep in eps:
                            if "$" in ep:
                                t, v = ep.split("$", 1)
                            else:
                                t, v = ("第%d集" % (len(names) + 1)), ep
                            names.append(re.sub(r"[$#]", "", t))
                            values.append(v)
                        if values:
                            froms.append(flag or ("线路%d" % (i + 1)))
                            urls.append("#".join("%s$%s" % (a, b) for a, b in zip(names, values)))
                except Exception:
                    pass
            if not froms:
                vod["msg"] = "未取到播放线路（getResN 接口无返回或结构变化）"
            vod["vod_play_from"] = "$$$".join(froms)
            vod["vod_play_url"] = "$$$".join(urls)
            result.append(vod)
        return {"list": result}

    # ================= 入口：播放 =================
    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "")
        return {"url": raw, "parse": 0, "playUrl": "",
                "header": json.dumps({"User-Agent": self.IMG_UA}, ensure_ascii=False)}
