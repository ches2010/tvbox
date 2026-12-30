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
    """美剧迷（MeijuMi）— meijumi.xyz，磁力/ed2k 下载站。

    来源：jar/XYQ.jar → com.github.catvod.spider.MeijuMi（反编译完整）。
    - 站点根默认 https://www.meijumi.xyz，ext 非空时覆盖（Java: init → f102 = str）；
    - 请求头：固定 Chrome/94 UA + Referer = 站点根；封面地址后拼 @Headers={"User-Agent":…}；
    - homeContent：首页 `ul.nav-menu a`，跳过「更新/推荐/首页/韩剧/即将」，
      type_id=href、type_name=文字，filter 为真时回空 filters；
    - categoryContent：第 1 页模板 `{cateId}`，第 2 页起 `{cateId}page/<pg>/`；
      条目取 `div#post_list_box article`：标题 a@title（去掉「迅雷下载」）、封面 img@src、
      副标题 `.gxts`、链接 a@href；
    - searchContent：站点 + /?s=<关键词>，条目选择器 `ul.search-page article`，字段同分类；
    - detailContent：封面 `div.single-content img`、标题 `.entry-title`（去掉「迅雷下载」），
      剧集 `div.single-content a[href^=magnet],a[href^=ed2k]`，
      ed2k 用 \\|file\\|(.*?)\\|、magnet 用 (^|&)dn=([^&]*)(&|$) 取集名；线路名「美剧迷」；
    - playerContent：tvbox / ed2k 开头 → parse=0 直接交 App，其它 → parse=1 带 UA 头。
    """

    SITE_DEFAULT = "https://www.meijumi.xyz"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/94.0.4606.54 Safari/537.36")
    SKIP_MENU = ("更新", "推荐", "首页", "韩剧", "即将")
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

    @staticmethod
    def _img(url):
        if not url:
            return ""
        return url + "@Headers=" + json.dumps({"User-Agent": Spider.UA}, ensure_ascii=False)

    @staticmethod
    def _unquote(text):
        text = str(text or "")
        out = bytearray()
        i = 0
        while i < len(text):
            if text[i] == "%" and i + 2 < len(text) + 1:
                try:
                    out.append(int(text[i + 1:i + 3], 16))
                    i += 3
                    continue
                except Exception:
                    pass
            out.extend(text[i].encode("utf-8", "replace"))
            i += 1
        return out.decode("utf-8", "replace")

    def _items(self, html):
        items = []
        for box in _select(html, "div#post_list_box article"):
            links = _select(box, "a")
            if not links:
                continue
            href = _attr(links[0], "href")
            if not href:
                continue
            title = _attr(links[0], "title").replace("迅雷下载", "").strip()
            img = _select(box, "img")
            pic = self._img(_attr(img[0], "src")) if img else ""
            sub = _select(box, ".gxts")
            items.append({"vod_id": href if href.startswith("http") else self.site + href,
                          "vod_name": title or _text(links[0]),
                          "vod_pic": pic, "vod_remarks": _text(sub[0]) if sub else ""})
        return items

    # ================= 入口：分类 =================
    def homeContent(self, filter):
        html = self._get(self.site + "/")
        classes = []
        for a in _select(html, "ul.nav-menu a"):
            name = _text(a)
            if not name or any(k in name for k in self.SKIP_MENU):
                continue
            href = _attr(a, "href")
            if href:
                classes.append({"type_id": href, "type_name": name})
        result = {"class": classes}
        if filter:
            result["filters"] = {}
        return result

    def categoryContent(self, tid, pg, filter, extend):
        n = int(str(pg or 1))
        path = str(tid) if n == 1 else "%spage/%d/" % (tid, n)
        ex = extend if isinstance(extend, dict) else {}
        for k, v in ex.items():
            if str(v):
                path = path.replace("{" + str(k) + "}", str(v))
        path = re.sub(r"\\{cateId\\}", str(tid), path)
        url = path if path.startswith("http") else self.site + "/" + path.lstrip("/")
        html = self._get(url)
        if "search-page" in url:
            items = self._items_search(html)
        else:
            items = self._items(html)
        return {"list": items, "page": n, "pagecount": self.MAX_PAGE,
                "limit": len(items), "total": self.MAX_PAGE}

    def _items_search(self, html):
        items = []
        for box in _select(html, "ul.search-page article"):
            links = _select(box, "a")
            if not links:
                continue
            href = _attr(links[0], "href")
            if not href:
                continue
            title = _attr(links[0], "title").replace("迅雷下载", "").strip()
            img = _select(box, "img")
            sub = _select(box, ".gxts")
            items.append({"vod_id": href if href.startswith("http") else self.site + href,
                          "vod_name": title or _text(links[0]),
                          "vod_pic": self._img(_attr(img[0], "src")) if img else "",
                          "vod_remarks": _text(sub[0]) if sub else ""})
        return items

    # ================= 入口：搜索 =================
    def searchContent(self, key, quick, pg="1"):
        wd = str(key or "").strip()
        n = int(str(pg or 1))
        if not wd:
            return {"list": [], "page": n, "pagecount": n, "limit": 0}
        html = self._get(self.site + "/?s=" + quote(wd))
        items = self._items_search(html)
        return self.page(items, n, 20)

    # ================= 入口：详情 =================
    def detailContent(self, ids):
        result = []
        for vid in ids:
            url = vid if str(vid).startswith("http") else self.site + str(vid)
            html = self._get(url)
            pics = _select(html, "div.single-content img")
            pic = self._img(_attr(pics[0], "src")) if pics else ""
            titles = _select(html, ".entry-title")
            name = _text(titles[0]).replace("迅雷下载", "").strip() if titles else ""
            names, values = [], []
            for a in _select(html, "div.single-content a[href^=magnet],a[href^=ed2k]"):
                href = _attr(a, "href")
                if not href:
                    continue
                title = _text(a)
                decoded = self._unquote(href)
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
            result.append({"vod_id": url, "vod_name": name, "vod_pic": pic,
                           "vod_remarks": "", "vod_content": "",
                           "vod_play_from": "美剧迷",
                           "vod_play_url": "#".join("%s$%s" % (a, b) for a, b in zip(names, values))})
        return {"list": result}

    # ================= 入口：播放 =================
    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "")
        if raw.startswith("tvbox") or raw.startswith("ed2k"):
            return {"url": raw, "parse": 0, "playUrl": ""}
        return {"url": raw, "parse": 1, "playUrl": "", "header": {"User-Agent": self.UA}}
