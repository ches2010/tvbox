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
    """Xb6v（xb6v.com，EmpireCMS 站点），来源 jar/custom_spider.jar → com.github.catvod.spider.Xb6v。

    jar 的 homeContent 未能反编译出 Java 源码（只有字节码），这里按字节码逻辑逐条还原：
      · 菜单 #menus > li > a，跳过前 2 项与最后 1 项
      · "电视剧" 分类额外带 cateId 二级筛选（取该 li 下的子菜单 a）
      · 列表 #post_container .post_hover 里的 [class=zoom] / img / [rel=category tag]
    """

    BASE = "https://www.xb6v.com"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
    HEADERS = {"User-Agent": UA, "Referer": BASE + "/"}

    def __init__(self):
        self.net = None
        self._sa = ""
        self._sb = ""

    def init(self, extend=None):
        self._sa = ""
        self._sb = ""

    # ---------- 底层 ----------
    def _req(self, url, method="GET", body=None, extra=None):
        h = dict(self.HEADERS)
        if extra:
            h.update(extra)
        opts = {"timeout": TIMEOUT, "headers": h, "method": method}
        if body is not None:
            opts["body"] = body
        r = self.net.req(url, opts)
        if r.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (r.get("error"), url))
        code = r.get("code") or 0
        c = r.get("content")
        if isinstance(c, (bytes, bytearray)):
            c = bytes(c).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return (c or ""), r

    def _get(self, url):
        return self._req(url)[0]

    # ---------- 解析 ----------
    @staticmethod
    def _reg(text, pattern):
        m = re.search(pattern, str(text or ""), re.S)
        return m.group(1).strip() if m else ""

    @staticmethod
    def _clean_tags(s):
        s = str(s or "")
        s = s.replace("<br>", "").replace("&nbsp;", "").replace("&amp;", "")
        s = s.replace("middot;", "・").replace("　　", ",")
        s = s.replace("　", "")
        return s

    @staticmethod
    def _strip_tags(s):
        s = str(s or "")
        s = re.sub(r"</?[^>]+>", "", s)
        s = s.replace("\n", "").replace("&amp;", "").replace("middot;", "・")
        s = s.replace("ldquo;", "【").replace("rdquo;", "】").replace("　", "")
        return s.strip()

    @staticmethod
    def _top_blocks(html, tag):
        """取某容器内“顶层”的子元素块（避免把子菜单的 li 也当成一级菜单）。"""
        out = []
        i = 0
        pat = re.compile(r"<(/?)(%s)\b[^>]*>" % tag, re.I)
        while True:
            m = pat.search(html or "", i)
            if not m:
                break
            if m.group(1) == "/":
                i = m.end()
                continue
            blk = _block(html, m.group(0), m.start())
            out.append(blk)
            i = m.start() + max(len(blk), 1)
        return out

    def _parse_list(self, html):
        items = []
        for box in _select(html, "#post_container .post_hover"):
            zoom = _select(box, "[class=zoom]")
            if not zoom:
                continue
            href = _attr(zoom[0], "href")
            title = re.sub(r"</?[^>]+>", "", _attr(zoom[0], "title") or _text(zoom[0]))
            img = _select(zoom[0], "img")
            pic = _attr(img[0], "src") if img else ""
            cat = _select(box, "[rel=category tag]")
            items.append({"vod_id": href, "vod_name": title,
                          "vod_pic": pic, "vod_remarks": _text(cat[0]) if cat else ""})
        return items

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        html = self._get(self.BASE)
        classes = []
        filters = {}
        menus = _select(html, "#menus")
        blocks = self._top_blocks(menus[0], "li") if menus else []
        for i, li in enumerate(blocks):
            links = _select(li, "a")
            if not links:
                continue
            href = _attr(links[0], "href")
            name = _text(links[0])
            if not href:
                continue
            if name == "电视剧" and href not in filters:
                vals = [{"n": "不限", "v": ""}]
                for a in links[1:]:
                    h2 = _attr(a, "href")
                    vals.append({"n": _text(a), "v": h2.replace(href, "")})
                filters[href] = [{"key": "cateId", "name": "类型", "value": vals}]
            classes.append({"type_id": href, "type_name": name})
        # 字节码里跳过前 2 项与最后 1 项
        if len(classes) > 3:
            classes = classes[2:-1]
        items = self._parse_list(html)
        out = {"class": classes, "list": items}
        if filters:
            out["filters"] = filters
        return out

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        ext = extend or {}
        url = self.BASE + str(tid) + str(ext.get("cateId") or "")
        if str(pg) != "1":
            url += "index_" + str(pg) + ".html"
        html = self._get(url)
        items = self._parse_list(html)
        pages = _select(html, ".pagination > a")
        pagecount = 0
        if pages:
            href = _attr(pages[-1], "href")
            m = re.search(r"index_(.*?)\.html", href)
            if m and m.group(1).isdigit():
                pagecount = int(m.group(1))
        try:
            num = int(str(pg))
        except Exception:
            num = 1
        if not pagecount:
            pagecount = num
        total = len(items) + (num - 1) * 18 if num == pagecount else pagecount * 18
        return {"list": items, "page": num, "pagecount": pagecount,
                "limit": 18, "total": total}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        result = []
        for vid in ids:
            vid = str(vid)
            url = vid if vid.startswith("http") else self.BASE + vid
            r = self.net.req(url, {"timeout": TIMEOUT,
                                   "headers": {"User-Agent": self.UA}})
            if r.get("error"):
                raise RuntimeError("请求失败: %s (%s)" % (r.get("error"), url))
            code = r.get("code") or 0
            html = r.get("content") or ""
            if isinstance(html, (bytes, bytearray)):
                html = bytes(html).decode("utf-8", "replace")
            if code >= 400:
                raise RuntimeError("HTTP %s: %s" % (code, url))
            froms, urls = [], []
            idx = 0
            for box in _select(html, "#post_content"):
                eps = []
                for a in _select(box, "table a"):
                    href = _attr(a, "href")
                    if href.lower().startswith("magnet"):
                        eps.append("%s$%s" % (_text(a), href))
                if eps:
                    idx += 1
                    froms.append("磁力线路%d" % idx)
                    urls.append("#".join(eps))
            ctx = ""
            ctxs = _select(html, ".context")
            if ctxs:
                ctx = ctxs[0]
            h1 = _select(html, ".article_container > h1")
            name = _text(h1[0]) if h1 else ""
            img = _select(html, "#post_content img")
            pic = _attr(img[0], "src") if img else ""
            type_name = self._reg(ctx, r"◎类　　别　(.*?)<br>")
            if not type_name:
                cat = _select(html, "[rel=category tag]")
                type_name = _text(cat[0]) if cat else ""
            year = self._reg(ctx, r"◎年　　代　(.*?)<br>") or self._reg(ctx, r"首播:(.*?)<br>")
            area = self._reg(ctx, r"◎产　　地　(.*?)<br>") or self._reg(ctx, r"地区:(.*?)<br>")
            pub = self._reg(ctx, r"◎上映日期　(.*?)<br>")
            actor = (self._reg(ctx, r"◎演　　员　(.*?)</p>")
                     or self._reg(ctx, r"◎主　　演　(.*?)</p>")
                     or self._reg(ctx, r"主演:(.*?)<br>"))
            director = self._reg(ctx, r"◎导　　演　(.*?)<br>") or self._reg(ctx, r"导演:(.*?)<br>")
            desc = self._reg(ctx, r"◎简　　介(.*?)<hr>") or self._reg(ctx, r"简介(.*?)</p>")
            result.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": pic,
                "type_name": self._strip_tags(type_name),
                "vod_year": self._strip_tags(year),
                "vod_area": self._strip_tags(area),
                "vod_remarks": self._strip_tags(pub),
                "vod_actor": self._clean_tags(actor),
                "vod_director": self._clean_tags(director),
                "vod_content": self._strip_tags(desc),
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
        num = int(str(pg)) if str(pg).isdigit() else 1
        if num > 1:
            if not (self._sa and self._sb):
                raise RuntimeError("缺少 searchid，请先搜索第 1 页")
            html = self._get(self._sa + str(num - 1) + self._sb)
            items = self._parse_list(html)
            return {"list": items, "page": num, "pagecount": num, "limit": len(items) or 20,
                    "total": len(items)}
        form = {"show": "title", "tempid": "1", "tbname": "article", "mid": "1",
                "dopost": "search", "submit": "", "keyboard": str(key or "")}
        body = "&".join("%s=%s" % (k, quote(str(v), safe="")) for k, v in form.items())
        html, resp = self._req(self.BASE + "/e/search/index.php", "POST", body,
                               {"Origin": self.BASE, "Content-Type":
                                "application/x-www-form-urlencoded"})
        final = ""
        for k in ("url", "finalUrl", "redirectUrl", "location"):
            if resp.get(k):
                final = str(resp.get(k))
                break
        if not final:
            headers = resp.get("headers")
            if isinstance(headers, dict):
                for k, v in headers.items():
                    if str(k).lower() == "location" and v:
                        final = str(v)
                        break
        sid = ""
        if "?searchid=" in final or "&searchid=" in final:
            sep = "?searchid=" if "?searchid=" in final else "&searchid="
            part = final.split(sep, 1)[0]
            sid = final.split(sep, 1)[1].split("&")[0]
            self._sa = part + "index.php?page="
            self._sb = "&searchid=" + sid
        else:
            m = re.search(r"searchid=(\d+)", html or "")
            if m:
                self._sa = self.BASE + "/e/search/result/index.php?page="
                self._sb = "&searchid=" + m.group(1)
        items = self._parse_list(html)
        return {"list": items, "page": 1, "pagecount": 1, "limit": len(items) or 20,
                "total": len(items)}
