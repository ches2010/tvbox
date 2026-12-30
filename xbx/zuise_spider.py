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
    """最色（zuise.co），来源 jar/pg23_spider.jar → com.github.catvod.spider.Zuise。

    · 首页数据来自 https://zuise.co/ ，分类链接形如 /list/<id>
    · 分类页 /list/<id>-read-id-N-p-<page>（jar 把 /list/19 转成 …/list/19-read-id-19-p-2）
    · 详情页解析 var cms_player = {...} 里的 url，取不到则回退到当前请求 URL
    · 播放直链（parse=0）
    """

    BASE = "https://zuise.co/"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")

    def __init__(self):
        self.net = None

    def init(self, extend=None):
        pass

    @property
    def headers(self):
        return {"User-Agent": self.UA, "Referer": self.BASE, "Cookie": "ff_entry=zuise.co",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}

    # ---------- 底层 ----------
    def _get(self, url, timeout=TIMEOUT):
        r = self.net.req(url, {"timeout": timeout, "headers": dict(self.headers)})
        if r.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (r.get("error"), url))
        code = r.get("code") or 0
        c = r.get("content")
        if isinstance(c, (bytes, bytearray)):
            c = bytes(c).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return c or ""

    # ---------- 解析 ----------
    @staticmethod
    def _cards(html):
        """列表项：div.ff-vodlist__box 里的 a（href/title/data-original），以及 .ff-vodlist__detail span 的备注。"""
        items = []
        for box in _select(html, "div.ff-vodlist__box"):
            a = _select(box, "a")
            if not a:
                continue
            href = _attr(a[0], "href")
            if not href:
                continue
            name = _attr(a[0], "title") or _text(a[0])
            pic = _attr(a[0], "data-original")
            if not pic:
                im = _select(a[0], "img")
                pic = _attr(im[0], "data-original") if im else ""
            remark = ""
            span = _select(box, "span.pic-text")
            if span:
                remark = _text(span[0])
            items.append({"vod_id": href, "vod_name": name, "vod_pic": pic,
                          "vod_remarks": remark})
        return items

    @staticmethod
    def _cols(html):
        """首页/分类页：div.container 下的 ul > li > a[href 含 /list/]。"""
        classes = []
        seen = set()
        for a in _select(html, "ul > li > a"):
            href = _attr(a, "href") or ""
            if "/list/" not in href:
                continue
            if href in seen:
                continue
            seen.add(href)
            classes.append({"type_id": href, "type_name": _text(a)})
        return classes

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        html = self._get(self.BASE)
        return {"class": self._cols(html), "list": self._cards(html)}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        tid = str(tid)
        # jar: 把 /list/19 变成 /list/19-read-id-19-p-<page>
        if "-read-id-" in tid:
            url = tid
        else:
            head, _, tail = tid.rpartition("/")
            if head:
                url = "%s-read-id-%s-p-%s" % (head, tail, str(pg))
            else:
                url = tid
        if not url.startswith("http"):
            url = self.BASE.rstrip("/") + "/" + url.lstrip("/")
        html = self._get(url)
        items = self._cards(html)
        try:
            num = int(str(pg))
        except Exception:
            num = 1
        return {"list": items, "page": num, "pagecount": num + 1,
                "limit": len(items) or 20, "total": len(items)}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        result = []
        for vid in ids:
            vid = str(vid)
            url = vid if vid.startswith("http") else self.BASE.rstrip("/") + "/" + vid.lstrip("/")
            html = self._get(url)
            play = ""
            for m in re.finditer(r"cms_player\s*=\s*(\{.*?\})\s*;", html, re.S):
                try:
                    obj = json.loads(m.group(1))
                except Exception:
                    continue
                if isinstance(obj, dict) and obj.get("url"):
                    play = str(obj.get("url"))
                    break
            if not play:
                m = re.search(r'cms_player\s*=\s*\{[^}]*"url"\s*:\s*"([^"]+)"', html, re.S)
                if m:
                    play = m.group(1).replace("\\/", "/")
            desc = ""
            md = re.search(r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']*)["\']',
                           html, re.I)
            if md:
                desc = md.group(1)
            if not desc:
                md = re.search(r'<meta[^>]+content=["\']([^"\']*)["\'][^>]+name=["\']description["\']',
                               html, re.I)
                if md:
                    desc = md.group(1)
            result.append({
                "vod_id": vid,
                "vod_name": desc,
                "vod_pic": "",
                "vod_remarks": "最色",
                "vod_play_from": "最色",
                "vod_play_url": "播放$" + (play or url),
            })
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        url = str(id or "")
        if url.startswith("播放$"):
            url = url.split("$", 1)[1]
        return {"parse": 0, "url": url, "header": json.dumps(self.headers),
                "jx": "", "playUrl": ""}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        """站点实际搜索入口为 /index.php?s=vod-search&wd=<关键词>（GET，返回含 div.ff-vodlist__box 的结果页）。"""
        num = int(str(pg)) if str(pg).isdigit() else 1
        url = "%sindex.php?s=vod-search&wd=%s" % (self.BASE, quote(str(key or "")))
        if num > 1:
            url += "&page=%d" % num
        html = self._get(url)
        items = self._cards(html)
        return {"list": items, "page": num, "pagecount": num + 1,
                "limit": len(items) or 20, "total": len(items)}
