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
    """80s God（BLSGod）— 80sgod.com，磁力/ed2k 下载站。

    来源：jar/XYQ.jar → com.github.catvod.spider.BLSGod（detailContent 反编译失败，
    其余入口完整；详情按列表页同款规则尽力还原，见下方说明）。
    - 站点根默认 https://www.80sgod.com，ext 非空时覆盖；页面编码 utf-8；
    - homeContent：固定分类「电影&剧集&综艺&动漫&音乐MV」
      对应「movie/list/---&ju/list/----0&zy/list/----4&dm/list/----14&mv/list/---」，
      filters 用 Java 内置的那段 JSON（movie/dm/ju 各有子分类，zy/mv 为空）；
    - categoryContent：URL = 站点 + /<分类>--p/<页码>/；
      条目用 Jsoup 风格规则 `.me1||.me3&&li`（.me1 取不到就回落 .me3，再取其中的 li）：
      标题 h3、封面 img 的 _src 或 src、副标题最后一个 span 的文字、链接 a@href；
    - homeVideoContent：首页 `div.left li`：标题 a 文字、封面 img@src、
      副标题 = `span.tip` 文字去掉标题本身、链接 a@href；
    - searchContent：POST 站点 + /search，字段 keyword=<关键词>；
      条目取 `ul.search_list li`：标题 a 文字、副标题 em 文字、链接 a@href；
    - detailContent：Java 该方法反编译失败（Method dump skipped）。
      这里按站内常见结构尽力还原：封面取正文首图、标题取 h1/h2，
      剧集取页面里的 magnet/ed2k 链接；还原不了就回 msg，不假造成功；
    - playerContent：tvbox / ed2k 开头 → parse=0，其它 → parse=1 带 UA 头。
    """

    SITE_DEFAULT = "https://www.80sgod.com"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/94.0.4606.54 Safari/537.36")
    CLASS_NAMES = "电影&剧集&综艺&动漫&音乐MV".split("&")
    CLASS_IDS = "movie/list/---&ju/list/----0&zy/list/----4&dm/list/----14&mv/list/---".split("&")
    FILTERS = {
        "movie/list/---": [{"name": "分类", "key": "cateId", "value": [
            {"v": "", "n": "全部"}, {"v": "movie/list/---1-", "n": "国语电影"},
            {"v": "movie/list/2----", "n": "喜剧片"}, {"v": "movie/list/1----", "n": "动作片"},
            {"v": "movie/list/6----", "n": "恐怖片"}, {"v": "movie/list/3----", "n": "爱情片"},
            {"v": "movie/list/4----", "n": "科幻片"}]}],
        "dm/list/----14": [{"name": "分类", "key": "cateId", "value": [
            {"v": "", "n": "全部"}, {"v": "dm/list/l----14", "n": "连载动漫"},
            {"v": "dm/list/j----14", "n": "剧场版动漫"}]}],
        "ju/list/----0": [{"name": "分类", "key": "cateId", "value": [
            {"v": "", "n": "全部"}, {"v": "ju/list/----9", "n": "大陆剧"},
            {"v": "ju/list/----11", "n": "日韩剧"}, {"v": "ju/list/----12", "n": "欧美剧"},
            {"v": "ju/list/----10", "n": "港台剧"}]}],
        "zy/list/----4": [],
        "mv/list/---": [],
    }
    MAX_PAGE = 2147483647

    def __init__(self):
        self.net = None
        self.site = self.SITE_DEFAULT

    def init(self, extend=""):
        ext = str(extend or "").strip()
        if ext:
            self.site = ext.rstrip("/")

    def _headers(self):
        return {"User-Agent": self.UA, "Referer": self.site + "/"}

    def _get(self, url):
        resp = self.net.req(url, {"timeout": TIMEOUT, "headers": self._headers()})
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp["error"], url))
        if (resp.get("code") or 0) >= 400:
            raise RuntimeError("HTTP %s: %s" % (resp.get("code"), url))
        return resp.get("content") or ""

    def _post(self, url, fields):
        body = "&".join("%s=%s" % (k, quote(str(v))) for k, v in fields.items())
        headers = self._headers()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        resp = self.net.req(url, {"timeout": TIMEOUT, "headers": headers, "method": "POST", "body": body})
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp["error"], url))
        if (resp.get("code") or 0) >= 400:
            raise RuntimeError("HTTP %s: %s" % (resp.get("code"), url))
        return resp.get("content") or ""

    def _abs(self, url):
        url = str(url or "").strip()
        if not url:
            return ""
        return url if url.startswith("http") else self.site + url

    @staticmethod
    def _img(url):
        if not url:
            return ""
        return url + "@Headers=" + json.dumps({"User-Agent": Spider.UA}, ensure_ascii=False)

    def _list_items(self, html):
        """`.me1||.me3&&li`：.me1 取不到回落 .me3，再取其中 li。"""
        blocks = _select(html, ".me1") or _select(html, ".me3")
        items = []
        for block in blocks:
            for li in _select(block, "li"):
                links = _select(li, "a")
                if not links:
                    continue
                href = _attr(links[0], "href")
                if not href:
                    continue
                h3 = _select(li, "h3")
                img = _select(li, "img")
                pic = _attr(img[0], "_src") or _attr(img[0], "src") if img else ""
                spans = _select(li, "span")
                remark = _text(spans[-1]) if spans else ""
                items.append({"vod_id": self._abs(href),
                              "vod_name": _text(h3[0]) if h3 else _text(links[0]),
                              "vod_pic": self._img(self._abs(pic)),
                              "vod_remarks": remark})
        return items

    # ================= 入口：分类 =================
    def homeContent(self, filter):
        classes = [{"type_id": i, "type_name": n} for i, n in zip(self.CLASS_IDS, self.CLASS_NAMES)]
        result = {"class": classes}
        if filter:
            result["filters"] = self.FILTERS
        return result

    def categoryContent(self, tid, pg, filter, extend):
        n = int(str(pg or 1))
        url = "%s/%s--p/%d/" % (self.site, tid, n)
        items = self._list_items(self._get(url))
        return {"list": items, "page": n, "pagecount": self.MAX_PAGE,
                "limit": len(items), "total": self.MAX_PAGE}

    # ================= 入口：首页推荐 =================
    def homeVideoContent(self):
        html = self._get(self.site + "/")
        items = []
        for li in _select(html, "div.left li"):
            links = _select(li, "a")
            if not links:
                continue
            href = _attr(links[0], "href")
            if not href:
                continue
            name = _text(links[0]).strip()
            img = _select(li, "img")
            pic = self._img(self._abs(_attr(img[0], "src"))) if img else ""
            tip = _select(li, "span.tip")
            remark = _text(tip[0]).replace(name, "") if tip else ""
            items.append({"vod_id": self._abs(href), "vod_name": name,
                          "vod_pic": pic, "vod_remarks": remark})
        return {"list": items}

    # ================= 入口：搜索 =================
    def searchContent(self, key, quick, pg="1"):
        wd = str(key or "").strip()
        n = int(str(pg or 1))
        if not wd:
            return {"list": [], "page": n, "pagecount": n, "limit": 0}
        html = self._post(self.site + "/search", {"keyword": wd})
        items = []
        for li in _select(html, "ul.search_list li"):
            links = _select(li, "a")
            if not links:
                continue
            href = _attr(links[0], "href")
            if not href:
                continue
            em = _select(li, "em")
            items.append({"vod_id": self._abs(href), "vod_name": _text(links[0]),
                          "vod_pic": "", "vod_remarks": _text(em[0]) if em else ""})
        return self.page(items, n, 20)

    # ================= 入口：详情 =================
    def detailContent(self, ids):
        result = []
        for vid in ids:
            url = self._abs(str(vid))
            html = self._get(url)
            imgs = _select(html, "div.content img") or _select(html, "img")
            pic = self._img(self._abs(_attr(imgs[0], "src"))) if imgs else ""
            titles = _select(html, "h1") or _select(html, "h2")
            name = _text(titles[0]) if titles else ""
            names, values = [], []
            for a in _select(html, "a[href^=magnet],a[href^=ed2k]"):
                href = _attr(a, "href")
                if not href:
                    continue
                title = _text(a)
                decoded = re.sub(r"%([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), href)
                if href.startswith("ed2k:"):
                    m = re.search(r"\\|file\\|(.*?)\\|", decoded)
                    if m:
                        title = m.group(1)
                elif href.startswith("magnet:"):
                    m = re.search(r"(^|&)dn=([^&]*)(&|$)", decoded)
                    if m:
                        title = m.group(2)
                names.append(re.sub(r"[$#]", "", title) or ("第%d集" % (len(names) + 1)))
                values.append(href)
            vod = {"vod_id": url, "vod_name": name, "vod_pic": pic,
                   "vod_remarks": "", "vod_content": "",
                   "vod_play_from": "80s God", "vod_play_url": ""}
            if values:
                vod["vod_play_url"] = "#".join("%s$%s" % (a, b) for a, b in zip(names, values))
            else:
                vod["msg"] = "详情页未解析到磁力/ed2k（Java 版 detailContent 反编译失败，此为尽力还原）"
            result.append(vod)
        return {"list": result}

    # ================= 入口：播放 =================
    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "")
        if raw.startswith("tvbox") or raw.startswith("ed2k"):
            return {"url": raw, "parse": 0, "playUrl": ""}
        return {"url": raw, "parse": 1, "playUrl": "", "header": {"User-Agent": self.UA}}
