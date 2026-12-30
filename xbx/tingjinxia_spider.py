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
    """堇夏听书（m.ting15.com），来源 jar/spider.jar → com.github.catvod.spider.TingJinxia。

    站点为「有听网」手机版：
      · 分类固定 9 类（wuxiaxuanhuan 武侠玄幻 等），分类页 /<tid>/ 与 /<tid>/index<N>.html
      · 列表：section a[href$=.html]:has(h3)（jar 先试 .clist > a[href]，为空再回退）
      · 详情：.binfo h1、.bimg img@src、.binfo p（作者/类型/状态/播音）、.intro p 简介、
              .plist a.f 分集（文本$href）
      · 播放：分集页 meta[name=_b/_p/_cp/_c] → POST /?s=api-getneoplay
              （bookId, isPay, page, xt）→ status==1 时取 url / ourl
      · 搜索：/?s=ting-search-wd-<关键词>
    """

    BASE = "https://m.ting15.com"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36")
    CLASSES = [("wuxiaxuanhuan", "武侠玄幻"), ("kongbulingyi", "恐怖灵异"),
               ("tuilixuanyi", "推理悬疑"), ("dushiyanqing", "都市言情"),
               ("jiatinglunli", "家庭伦理"), ("wenxuemingzhu", "文学名著"),
               ("jingdianpingshu", "经典评书"), ("quyixiqu", "曲艺戏曲"),
               ("xiangshengxiaopin", "相声小品")]

    def __init__(self):
        self.net = None
        self._cookie = ""

    def init(self, extend=None):
        self._cookie = ""

    @property
    def headers(self):
        h = {"User-Agent": self.UA, "Referer": self.BASE + "/"}
        if self._cookie:
            h["Cookie"] = self._cookie
        return h

    # ---------- 底层 ----------
    def _get(self, url, capture_cookie=False):
        r = self.net.req(url, {"timeout": TIMEOUT, "headers": dict(self.headers)})
        if r.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (r.get("error"), url))
        code = r.get("code") or 0
        c = r.get("content")
        if isinstance(c, (bytes, bytearray)):
            c = bytes(c).decode("utf-8", "replace")
        if capture_cookie:
            hdrs = r.get("headers") or {}
            sc = hdrs.get("set-cookie") or hdrs.get("Set-Cookie") or ""
            if sc:
                self._cookie = str(sc).split(";")[0].strip()
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return (c or "").lstrip("\ufeff")

    def _post(self, url, fields):
        h = dict(self.headers)
        h["Content-Type"] = "application/x-www-form-urlencoded"
        h["Referer"] = url
        body = "&".join("%s=%s" % (k, quote(str(v))) for k, v in fields.items())
        r = self.net.req(url, {"timeout": TIMEOUT, "headers": h, "method": "POST",
                               "body": body})
        if r.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (r.get("error"), url))
        code = r.get("code") or 0
        c = r.get("content")
        if isinstance(c, (bytes, bytearray)):
            c = bytes(c).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return (c or "").lstrip("\ufeff")

    # ---------- 解析 ----------
    def _parse_list(self, html):
        items = []
        boxes = _select(html, ".clist > a[href]")
        if not boxes:
            boxes = _select(html, "section a[href$=.html]:has(h3)")
        if not boxes:
            # 首页「精品推荐」是 div.tlist 里的 a（href 形如 /jiatinglunli/2049.html，无 h3）
            boxes = [b for b in _select(html, "div.tlist > a[href]")]
        if not boxes:
            boxes = _select(html, "section a[href]:has(dl)")
        for a in boxes:
            href = _attr(a, "href").strip()
            if not href or href.startswith("http") or href.startswith("javascript:"):
                continue
            h3 = _select(a, "h3")
            name = _text(h3[0]) if h3 else ""
            if name.startswith("[") and "]" in name:
                name = name.split("]", 1)[1].strip()
            if not name:
                name = _text(a)
            img = _select(a, "dt img")
            if not img:
                img = _select(a, "img")
            pic = _attr(img[0], "src") if img else ""
            if pic and "@Referer=" not in pic:
                pic = pic + "@Referer=%s/@User-Agent=%s" % (self.BASE, self.UA)
            remark = ""
            for p in _select(a, "dd p"):
                t = _text(p)
                if t.startswith("连载") or t.startswith("状态"):
                    remark = t
                    break
            items.append({"vod_id": href, "vod_name": name, "vod_pic": pic,
                          "vod_remarks": remark})
        return items

    @staticmethod
    def _binfo(html, key):
        for p in _select(html, ".binfo p"):
            t = _text(p)
            if t.startswith(key) and len(t) > len(key):
                return t[len(key):].replace("：", "").strip()
        return ""

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        classes = [{"type_id": t, "type_name": n} for t, n in self.CLASSES]
        items = []
        try:
            items = self._parse_list(self._get(self.BASE + "/"))
        except Exception:
            items = []
        filters = {}
        for t, _n in self.CLASSES:
            filters[t] = [{"key": "order", "name": "排序",
                           "value": [{"n": "全部", "v": ""},
                                     {"n": "热门", "v": "hits"},
                                     {"n": "最新", "v": "addtime"}]}]
        return {"class": classes, "list": items, "filters": filters}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        ext = extend or {}
        order = ext.get("order") or ""
        try:
            num = max(int(str(pg)), 1)
        except Exception:
            num = 1
        if order:
            url = "%s/%s/index%s.html?order=%s" % (self.BASE, tid, num, order)
        elif num <= 1:
            url = "%s/%s/" % (self.BASE, tid)
        else:
            url = "%s/%s/index%d.html" % (self.BASE, tid, num)
        html = self._get(url)
        items = self._parse_list(html)
        pagecount = num + 1
        m = re.search(r"页次<span>\s*(\d+)\s*/\s*(\d+)", html)
        if m:
            try:
                pagecount = int(m.group(2))
            except Exception:
                pass
        return {"list": items, "page": num, "pagecount": pagecount,
                "limit": len(items) or 20, "total": len(items)}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        result = []
        for vid in ids:
            vid = str(vid)
            url = vid if vid.startswith("http") else self.BASE + "/" + vid.lstrip("/")
            html = self._get(url)
            h1 = _select(html, ".binfo h1")
            name = _text(h1[0]) if h1 else ""
            img = _select(html, ".bimg img")
            pic = _attr(img[0], "src") if img else ""
            if pic and "@Referer=" not in pic:
                pic = pic + "@Referer=%s/@User-Agent=%s" % (self.BASE, self.UA)
            author = self._binfo(html, "作者")
            type_name = self._binfo(html, "类型")
            status = self._binfo(html, "状态")
            anchor = self._binfo(html, "播音")
            desc = ""
            for p in _select(html, ".intro p"):
                t = _text(p)
                if t and "看APP" not in t and len(t) > 20:
                    desc = t
                    break
            eps = []
            for a in _select(html, ".plist a.f"):
                href = _attr(a, "href").strip()
                label = _text(a).strip()
                if href and label:
                    eps.append("%s$%s" % (label, href))
            result.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": pic,
                "vod_actor": author,
                "vod_director": anchor,
                "vod_remarks": status,
                "vod_content": desc,
                "type_name": type_name,
                "vod_play_from": "堇夏" if eps else "",
                "vod_play_url": "#".join(eps),
            })
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        path = str(id or "")
        if "$" in path:
            path = path.split("$", 1)[-1]
        if not path.startswith("/"):
            path = "/" + path
        url = self.BASE + path
        html = self._get(url, capture_cookie=True)

        def meta(name):
            ms = _select(html, "meta[name=%s]" % name)
            return _attr(ms[0], "content") if ms else ""

        book_id = meta("_b")
        is_pay = meta("_p")
        page = meta("_cp") or "1"
        xt = meta("_c")
        out = ""
        if book_id and is_pay:
            fields = {"bookId": book_id, "isPay": is_pay, "page": page}
            if xt:
                fields["xt"] = xt
            h = dict(self.headers)
            h["Referer"] = url
            h["Content-Type"] = "application/x-www-form-urlencoded"
            # 注意：必须用 dict 形态的 body（App 的 net.req 支持 dict 时按字段编码）；
            # 实测传 raw string 时服务端会返回 {"url":null,"status":1}，拿不到地址。
            r = self.net.req(self.BASE + "/?s=api-getneoplay",
                             {"timeout": TIMEOUT, "headers": h, "method": "POST",
                              "body": fields})
            if r.get("error"):
                raise RuntimeError("请求失败: %s (%s)" % (r.get("error"), url))
            code = r.get("code") or 0
            c = r.get("content") or ""
            if isinstance(c, (bytes, bytearray)):
                c = bytes(c).decode("utf-8", "replace")
            if code >= 400:
                raise RuntimeError("HTTP %s: %s" % (code, url))
            c = (c or "").lstrip("\ufeff")
            try:
                data = json.loads(c)
            except Exception:
                data = {}
            if data.get("status") == 1:
                out = data.get("url") or data.get("ourl") or ""
        if not out:
            # jar 的回退：分集页里的 audio#player 的 src
            au = _select(html, "audio#player")
            if au:
                out = _attr(au[0], "src") or ""
        if not out:
            out = url
        return {"parse": 0, "url": out, "header": json.dumps(self.headers),
                "jx": "", "playUrl": ""}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        url = "%s/?s=ting-search-wd-%s" % (self.BASE, quote(str(key or "")))
        html = self._get(url)
        items = self._parse_list(html)
        return {"list": items, "page": 1, "pagecount": 1, "limit": len(items) or 20,
                "total": len(items)}
