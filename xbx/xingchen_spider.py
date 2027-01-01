"""TVBox 站点源 — 星辰影视（www.ixcyy.tv）— CatVodSpider Python 爬虫（jar: spider.jar → XingChen）。"""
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
    """星辰影视（www.ixcyy.tv），来源 jar/spider.jar → com.github.catvod.spider.XingChen。

    站点结构（2027-01-01 实测）：
      · 首页 / ：推荐位 div.slide-time-list div.slide-time-bj（a@href、h3.slide-info-title、
        div.slide-time-img3 的 style 里 url(...)、span.slide-info-remarks 第 2 个是备注）
      · 分类 /vs/{tid}--------{pg}---.html ，分页链接同一形态；列表项 div.public-list-box
          a.public-list-exp@href/@title、img.gen-movie-img@data-src、span.public-list-prb 备注
      · 详情 /d-{id}.html ：h3.slide-info-title、div.detail-pic img@data-src、span.slide-info-remarks
        （第 1 备注 / 第 2 年份 / 第 3 地区）、div#height_limit 简介、
        div.slide-info 里 strong 以 导演/演员/主演/类型 开头时其后的 a 文本按组聚合；
        剧集：div.anthology-tab a（去掉尾部数字作为线路名）+ ul.anthology-list-play li a.this-link
      · 播放页 /p/{id}-{sid}-{nid}.html ：页面内含 "url":"…m3u8…"
      · 搜索 /s{kw}.html （kw 做 URL 编码），结果同样是 div.public-list-box
    """

    BASE = "https://www.ixcyy.tv"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36")
    CLASSES = [("1", "电影"), ("2", "电视剧"), ("3", "综艺"), ("4", "动漫"), ("5", "短剧")]

    def __init__(self):
        self.net = None

    def init(self, extend=""):
        ext = str(extend or "").strip()
        if ext:
            part = ext.split("$$$")[0].strip()
            if part.startswith("http") and len(part) > 7:
                self.BASE = part.rstrip("/")

    @property
    def headers(self):
        return {"User-Agent": self.UA, "Referer": self.BASE + "/",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}

    def _get(self, path):
        url = path if path.startswith("http") else self.BASE + path
        resp = self.net.req(url, {"timeout": TIMEOUT, "headers": dict(self.headers)})
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp.get("error"), url))
        code = resp.get("code") or 0
        content = resp.get("content")
        if isinstance(content, (bytes, bytearray)):
            content = bytes(content).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return content or ""

    def _abs(self, href):
        href = str(href or "").strip()
        if not href:
            return ""
        return href if href.startswith("http") else self.BASE + ("" if href.startswith("/") else "/") + href

    # ---------- 列表 ----------
    def _cards(self, html):
        """按 a.public-list-exp 逐个取窗口解析（分类页/搜索页结构略有差异）。"""
        items, seen = [], set()
        text = str(html or "")
        for m in re.finditer(r'<a[^>]*class="[^"]*public-list-exp[^"]*"[^>]*>', text):
            tag = m.group(0)
            href = _attr(tag, "href")
            if not href or href in seen:
                continue
            seen.add(href)
            window = text[m.end():m.end() + 1600]
            name = _attr(tag, "title")
            if not name:
                tm = re.search(r'class="thumb-txt"[^>]*>(.*?)</div>', window, re.S)
                if tm:
                    name = _text(tm.group(1))
            img = re.search(r'<img[^>]*class="[^"]*gen-movie-img[^"]*"[^>]*>', window)
            pic = _attr(img.group(0), "data-src") if img else ""
            if not name and img:
                name = re.sub(r"封面图?$", "", _attr(img.group(0), "alt") or "")
            rem = re.search(r'<span class="public-list-prb[^"]*"[^>]*>(.*?)</span>', window, re.S)
            items.append({"vod_id": href, "vod_name": name, "vod_pic": self._abs(pic),
                          "vod_remarks": _text(rem.group(1)) if rem else ""})
        return items

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        data = {"class": [{"type_id": k, "type_name": v} for k, v in self.CLASSES]}
        items = []
        try:
            items = self._home_list(self._get("/"))
        except Exception:
            items = []
        if not items:
            # 首页已改为静态壳（服务端不渲染列表），退化为「电影」第一页作为推荐
            try:
                items = self._cards(self._get("/vs/1--------1---.html"))
            except Exception:
                items = []
        data["list"] = items
        return data

    def _home_list(self, html):
        items = []
        for m in re.finditer(r'<div class="slide-time-bj[^"]*">(.*?)</div>\s*</div>', str(html or ""), re.S):
            box = m.group(1)
            am = re.search(r'<a[^>]*href="([^"]+)"', box)
            if not am:
                continue
            tm = re.search(r'<h3[^>]*class="[^"]*slide-info-title[^"]*"[^>]*>(.*?)</h3>', box, re.S)
            name = _text(tm.group(1)) if tm else ""
            if not name:
                continue
            pic = ""
            sm = re.search(r'class="[^"]*slide-time-img3[^"]*"[^>]*style="([^"]*)"', box)
            if sm:
                um = re.search(r"url\(['\"]?([^'\")]+)['\"]?\)", sm.group(1))
                if um:
                    pic = um.group(1)
            rem = re.findall(r'<span[^>]*class="[^"]*slide-info-remarks[^"]*"[^>]*>(.*?)</span>', box, re.S)
            items.append({"vod_id": am.group(1), "vod_name": name, "vod_pic": self._abs(pic),
                          "vod_remarks": _text(rem[1]) if len(rem) > 1 else ""})
        return items

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        n = max(1, int(str(pg or 1)))
        html = self._get("/vs/%s--------%d---.html" % (quote(str(tid)), n))
        items = self._cards(html)
        nums = [int(x) for x in re.findall(r"/vs/%s-+([0-9]{1,6})-+\.html" % re.escape(str(tid)), html)]
        pages = max(nums) if nums else (n if items else 1)
        return {"list": items, "page": n, "pagecount": max(n, pages),
                "limit": len(items) or 20}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        kw = str(key or "").strip()
        if not kw:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0}
        html = self._get("/s%s.html" % quote(kw))
        items = self._cards(html)
        return {"list": items, "page": 1, "pagecount": 1, "limit": len(items) or 20}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        result = []
        for vid in (ids or []):
            vid = str(vid or "").strip()
            if not vid:
                continue
            html = self._get(vid)
            name = ""
            tm = re.search(r'<h3[^>]*class="[^"]*slide-info-title[^"]*"[^>]*>(.*?)</h3>', html, re.S)
            if tm:
                name = _text(tm.group(1))
            pic = ""
            pm = re.search(r'<div[^>]*class="[^"]*detail-pic[^"]*"[^>]*>(.*?)</div>', html, re.S)
            if pm:
                im = re.search(r'<img[^>]*>', pm.group(1))
                if im:
                    pic = _attr(im.group(0), "data-src") or _attr(im.group(0), "src")
            remarks = [_text(x) for x in
                       re.findall(r'<span[^>]*class="[^"]*slide-info-remarks[^"]*"[^>]*>(.*?)</span>', html, re.S)]
            year = remarks[1] if len(remarks) > 1 else ""
            area = remarks[2] if len(remarks) > 2 else ""
            cm = re.search(r'<div[^>]*id="height_limit"[^>]*>(.*?)</div>', html, re.S)
            content = _text(cm.group(1)) if cm else ""
            director, actor, typ = [], [], []
            for sm in re.finditer(r"<strong[^>]*>(.*?)</strong>", html, re.S):
                key = _text(sm.group(1))
                tail = html[sm.end():sm.end() + 600]
                names = [_text(x) for x in re.findall(r'<a[^>]*>(.*?)</a>', tail[:tail.find("</div>") if "</div>" in tail else len(tail)], re.S)]
                names = [x for x in names if x]
                if key.startswith("导演"):
                    director.extend(names)
                elif key.startswith("演员") or key.startswith("主演"):
                    actor.extend(names)
                elif key.startswith("类型"):
                    typ.extend(names)
            froms, urls = [], []
            tabs = [_text(x) for x in
                    re.findall(r'<div[^>]*class="[^"]*anthology-tab[^"]*"[^>]*>(.*?)</div>', html, re.S)]
            tab_names = []
            for blk in tabs:
                tab_names.extend(_text(x) for x in re.findall(r'<a[^>]*>(.*?)</a>', blk, re.S))
            lists = re.findall(r'<ul[^>]*class="[^"]*anthology-list-play[^"]*"[^>]*>(.*?)</ul>', html, re.S)
            for i, blk in enumerate(lists):
                eps = []
                for em in re.finditer(r'<a[^>]*class="[^"]*this-link[^"]*"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', blk, re.S):
                    eps.append("%s$%s" % (_text(em.group(2)) or ("第%d集" % (len(eps) + 1)), em.group(1)))
                if not eps:
                    continue
                label = ""
                if i < len(tab_names):
                    label = re.sub(r"[0-9]+$", "", tab_names[i]).strip()
                froms.append(label or ("线路%d" % (i + 1)))
                urls.append("#".join(eps))
            vod = {
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": self._abs(pic) or DEFAULT_PIC,
                "vod_year": year,
                "vod_area": area,
                "vod_actor": ",".join(dict.fromkeys(actor)),
                "vod_director": ",".join(dict.fromkeys(director)),
                "vod_content": content,
                "type_name": ",".join(dict.fromkeys(typ)),
                "vod_remarks": remarks[0] if remarks else "",
                "vod_play_from": "$$$".join(froms),
                "vod_play_url": "$$$".join(urls),
            }
            if not urls:
                vod["vod_remarks"] = (vod["vod_remarks"] + " 无播放源").strip()
            result.append(vod)
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        path = str(id or "").strip()
        if not path:
            return {"parse": 0, "msg": "播放 id 为空"}
        try:
            html = self._get(path).replace("\\/", "/")
        except Exception as exc:
            return {"parse": 0, "msg": "解析失败: %s" % exc}
        m = re.search(r'"url"\s*:\s*"([^"]+\.m3u8[^"]*)"', html)
        if not m:
            return {"parse": 0, "msg": "页面内未找到 m3u8 地址"}
        return {"parse": 0, "url": m.group(1),
                "header": {"User-Agent": self.UA, "Referer": self.BASE + "/"}}
