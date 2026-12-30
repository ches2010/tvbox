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
    """酷吧（KubaCL）— kuba222.com，苹果CMS 模板站，磁力/ed2k 下载。

    来源：jar/XYQ.jar → com.github.catvod.spider.KubaCL（反编译完整）。
    - 站点根默认 https://www.kuba222.com，ext 非空时覆盖；
    - homeContent：固定分类「4K&电影&电视剧&动漫&纪录片」
      对应「topichtml/11&typehtml/1&typehtml/31&typehtml/4&typehtml/16」；
    - categoryContent：第 1 页 /vod<分类>.html，第 2 页起 /vod<分类>-<页码>.html；
      分类含 vodhtml 时直接返回空（Java 同款短路）；
      条目取 `ul.stui-vodlist li`：标题 h4、封面 `.lazyload@data-original`、
      副标题 `.pic-text`、链接 a@href；
    - searchContent：站点 + /index.php?m=vod-search（POST wd/submit），
      条目取 `ul.stui-vodlist__media li`，字段同分类；
    - detailContent：封面 `div.stui-content__thumb>a>img.lazyload@data-original`、
      标题 `div.stui-content__detail>h3`；线路 = 多个 `ul.downlist`，
      每线路的剧集从 script 里 `GvodUrls1 ="` 之后取，按 ### 拆分并倒序，
      线路名「酷吧列表1/2/…」；
    - playerContent：tvbox / ed2k 开头 → parse=0，其它 → parse=1 带手机 UA 头。
    """

    SITE_DEFAULT = "https://www.kuba222.com"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/94.0.4606.54 Safari/537.36")
    MOBILE_UA = ("Mozilla/5.0 (Linux; Android 13; Xiaomi 13 Pro) AppleWebKit/537.36 "
                 "(KHTML, like Gecko) Chrome/113.0.5672.131 Mobile Safari/537.36")
    CLASS_NAMES = "4K&电影&电视剧&动漫&纪录片".split("&")
    CLASS_IDS = "topichtml/11&typehtml/1&typehtml/31&typehtml/4&typehtml/16".split("&")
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

    def _items(self, html, selector):
        items = []
        for box in _select(html, selector):
            links = _select(box, "a")
            if not links:
                continue
            href = _attr(links[0], "href")
            if not href:
                continue
            h4 = _select(box, "h4")
            lazy = _select(box, ".lazyload")
            pic = _attr(lazy[0], "data-original") if lazy else ""
            pic_block = _select(box, ".pic-text")
            items.append({"vod_id": self._abs(href),
                          "vod_name": _text(h4[0]) if h4 else _text(links[0]),
                          "vod_pic": self._img(self._abs(pic)),
                          "vod_remarks": _text(pic_block[0]) if pic_block else ""})
        return items

    # ================= 入口：分类 =================
    def homeContent(self, filter):
        classes = [{"type_id": i, "type_name": n} for i, n in zip(self.CLASS_IDS, self.CLASS_NAMES)]
        result = {"class": classes}
        if filter:
            result["filters"] = {}
        return result

    def categoryContent(self, tid, pg, filter, extend):
        n = int(str(pg or 1))
        if "vodhtml" in str(tid):
            return {"list": [], "page": n, "pagecount": 1, "limit": 0, "total": 0}
        url = "%s/vod%s.html" % (self.site, tid) if n == 1 else "%s/vod%s-%d.html" % (self.site, tid, n)
        items = self._items(self._get(url), "ul.stui-vodlist li")
        return {"list": items, "page": n, "pagecount": self.MAX_PAGE,
                "limit": len(items), "total": self.MAX_PAGE}

    # ================= 入口：搜索 =================
    def searchContent(self, key, quick, pg="1"):
        wd = str(key or "").strip()
        n = int(str(pg or 1))
        if not wd:
            return {"list": [], "page": n, "pagecount": n, "limit": 0}
        html = self._post(self.site + "/index.php?m=vod-search", {"wd": wd, "submit": ""})
        items = self._items(html, "ul.stui-vodlist__media li")
        return self.page(items, n, 20)

    # ================= 入口：详情 =================
    def detailContent(self, ids):
        result = []
        for vid in ids:
            url = self._abs(str(vid))
            html = self._get(url)
            lazy = _select(html, "div.stui-content__thumb>a>img.lazyload")
            pic = self._img(self._abs(_attr(lazy[0], "data-original"))) if lazy else ""
            titles = _select(html, "div.stui-content__detail>h3")
            name = _text(titles[0]) if titles else ""
            froms, urls = [], []
            for i, box in enumerate(_select(html, "ul.downlist")):
                text = _text(box)
                if "GvodUrls1 =" in text:
                    payload = text.split("GvodUrls1 =", 1)[1].strip().strip('"')
                else:
                    scripts = _select(box, "script")
                    payload = ""
                    for sc in scripts:
                        if "GvodUrls1 =" in sc:
                            payload = _text(sc).split("GvodUrls1 =", 1)[1].strip().strip('"')
                            break
                if not payload:
                    continue
                eps = [x.strip() for x in payload.split("###") if x.strip()]
                eps.reverse()
                if eps:
                    froms.append("酷吧列表%d" % (i + 1))
                    urls.append("#".join(eps))
            result.append({"vod_id": url, "vod_name": name, "vod_pic": pic,
                           "vod_remarks": "", "vod_content": "",
                           "vod_play_from": "$$$".join(froms), "vod_play_url": "$$$".join(urls)})
        return {"list": result}

    # ================= 入口：播放 =================
    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "")
        if raw.startswith("tvbox") or raw.startswith("ed2k"):
            return {"url": raw, "parse": 0, "playUrl": ""}
        return {"url": raw, "parse": 1, "playUrl": "", "header": {"User-Agent": self.MOBILE_UA}}
