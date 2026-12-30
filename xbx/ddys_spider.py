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
    """低端影视 Ddys（ddys.pro）。

    来源：jar/XYQ.jar → com.github.catvod.spider.Ddys（--show-bad-code 反编译还原）。
    WordPress 结构的 VOD 站（电影/剧集），HTML 解析 + .wp-playlist-script 播放列表。

    - 站点 https://ddys.pro/：
      · 首页 li.menu-item a            分类导航（f64 提取 slug）
      · /category/<slug>/[page/N/]     分类分页（.post-page-numbers / div.nav-links a 翻页）
      · 列表项 div.post-box-container  .post-box-title a（标题/链接）+ .post-box-image img（封面）
      · 详情 div.post img（封面）/ h1.post-title（标题）/ div.abstract（简介，含 类型/年份/地区/演员/导演/简介 标记）
      · 播放 .wp-playlist-script       <script> 内 JSON 的 tracks[]（caption/src1/src3/srctype/subsrc）
      · 播放解析 https://ddys.pro/getvddr2/video?id=<src1>&type=mix → JSON.url
      · 备用源 https://v.ddys.pro<src3>；字幕 https://ddys.pro/subddr/<subsrc>
      · 搜索 https://ddys.pro/?s=<key>&post_type=post
    - vod_id 直接用影片页完整 URL（detailContent 直接抓取）。
    - 请求头：Chrome/91 UA + Referer https://ddys.pro/；首页响应 set-cookie 会缓存供后续请求（反爬）。
    - playerContent：getvddr2 解析出真实地址，parse=0 直连 + 自定义 header。
    站点沙箱内 DNS 解析失败（不可达），需 App 实测；tracks 的 src1/src3/srctype 取舍与字幕代理
    按反编译还原，若播放异常请以 App 实际响应微调（尤其 getvddr2 与 v.ddys.pro 的优先级）。
    """

    BASE = "https://ddys.pro/"
    CAT = "https://ddys.pro/category/"
    SEARCH = "https://ddys.pro/?s="
    GETVDD = "https://ddys.pro/getvddr2/video?id="
    SUBDDR = "https://ddys.pro/subddr/"
    VDD = "https://v.ddys.pro"
    UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.114 Safari/537.36"
    REFERER = "https://ddys.pro/"
    # filter 模式下从分类导航排除的项（按反编译还原）
    EXCLUDE = {"热映中", "欧美剧", "日剧", "韩剧", "华语剧", "其他地区", "全部",
               "欧美电影", "日韩电影", "华语电影", "新番", "动画", "纪录片", "综艺"}

    def __init__(self):
        self.net = None
        self._cookie = ""

    def init(self, extend=None):
        pass

    def _headers(self):
        h = {"User-Agent": self.UA, "Referer": self.REFERER}
        if self._cookie:
            h["Cookie"] = self._cookie
        return h

    def _get(self, url, capture_cookie=False):
        r = self.net.req(url, {"timeout": TIMEOUT, "headers": self._headers()})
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
        return c or ""

    # ---------- 列表解析 ----------
    def _parse_list(self, html):
        items = []
        for box in _select(html, "div.post-box-container"):
            links = _select(box, ".post-box-title a") or _select(box, "a")
            if not links:
                continue
            a = links[0]
            href = _attr(a, "href")
            title = _text(a)
            if not href:
                continue
            imgs = _select(box, ".post-box-image img") or _select(box, "img")
            pic = _attr(imgs[0], "src") if imgs else ""
            if "(" in title:
                name = title.split("(", 1)[0].strip()
                remarks = title.split("(", 1)[1].replace(")", "").strip()
            else:
                name, remarks = title.strip(), ""
            items.append({"vod_id": href, "vod_name": name, "vod_pic": pic, "vod_remarks": remarks})
        return items

    @staticmethod
    def _rex(pat, s):
        m = re.search(pat, str(s or ""))
        return m.group(1).strip() if m else ""

    # ---------- 入口：首页 ----------
    def homeContent(self, filter):
        html = self._get(self.BASE, capture_cookie=True)
        result = {"class": []}
        seen = set()
        for a in _select(html, "li.menu-item a"):
            name = _text(a)
            href = _attr(a, "href")
            if not name or not href:
                continue
            m = re.search(r"/category/([^/]+)/", href) or re.search(r"https://ddys\.pro/([^/]+)/", href)
            if not m:
                continue
            slug = m.group(1)
            if filter and name in self.EXCLUDE:
                continue
            if name in seen:
                continue
            seen.add(name)
            result["class"].append({"type_id": slug, "type_name": name})
        try:
            lst = self._parse_list(html)
            if lst:
                result["list"] = lst
        except Exception:
            pass
        return result

    # ---------- 入口：分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        url = self.CAT + str(tid) + "/"
        if pg > 1:
            url += "page/%d/" % pg
        html = self._get(url)
        if "没有找到您想要的结果" in _text(html):
            return {"list": [], "page": pg, "pagecount": pg, "limit": 0, "total": 0}
        items = self._parse_list(html)
        # 总页数：.post-page-numbers 的最大页码
        pagecount = pg
        nums = re.findall(r"/page/(\d+)", html)
        if nums:
            pagecount = max(int(x) for x in nums)
        return {"list": items, "page": pg, "pagecount": max(pagecount, pg), "limit": len(items) or 20, "total": len(items)}

    # ---------- 入口：详情 ----------
    def detailContent(self, ids):
        result = []
        for vid in ids:
            url = str(vid)
            html = self._get(url)
            imgs = _select(html, "div.post img")
            pic = _attr(imgs[0], "src") if imgs else ""
            titles = _select(html, "h1.post-title")
            title = _text(titles[0]) if titles else ""
            if "(" in title:
                name = title.split("(", 1)[0].strip()
                remarks = title.split("(", 1)[1].replace(")", "").strip()
            else:
                name, remarks = title.strip(), ""
            abs_ = _select(html, "div.abstract")
            abstract = _text(abs_[0]) if abs_ else ""
            play_from, play_url = [], []
            seen_line = set()
            for pl in _select(html, ".wp-playlist-script"):
                m = re.search(r"\{[\s\S]*\}", pl)
                if not m:
                    continue
                try:
                    data = json.loads(m.group(0))
                except Exception:
                    continue
                for tr in (data.get("tracks") or []):
                    if not isinstance(tr, dict):
                        continue
                    caption = str(tr.get("caption") or tr.get("src") or "").strip()
                    src1 = str(tr.get("src1") or "").strip()
                    src3 = str(tr.get("src3") or "").strip()
                    subsrc = str(tr.get("subsrc") or "").strip()
                    purl = ""
                    if src1:
                        purl = self.GETVDD + quote(src1) + "&type=mix"
                    elif src3:
                        purl = self.VDD + (src3 if src3.startswith("/") else "/" + src3)
                    if not purl:
                        continue
                    sub = self.SUBDDR + subsrc.lstrip("/") if subsrc else ""
                    label = caption or ("第%d集" % (len(play_url) + 1))
                    entry = "%s$%s" % (label, purl + ("|" + sub if sub else ""))
                    if entry not in seen_line:
                        seen_line.add(entry)
                        play_url.append(entry)
            if play_url:
                play_from.append("ddys")
            result.append({
                "vod_id": url,
                "vod_pic": pic,
                "vod_name": name,
                "vod_remarks": remarks,
                "type_name": self._rex(r"类型:(.*)制", abstract),
                "vod_year": self._rex(r"年份:(.*)简", abstract),
                "vod_area": self._rex(r"地区:(.*)年份", abstract),
                "vod_actor": self._rex(r"演员:(.*)类", abstract),
                "vod_director": self._rex(r"导演:(.*)演", abstract),
                "vod_content": self._rex(r"简介:(.*)", abstract) or abstract,
                "vod_play_from": "$$$".join(play_from),
                "vod_play_url": "#".join(play_url),
            })
        return {"list": result}

    # ---------- 入口：播放 ----------
    def playerContent(self, flag, id, vipFlags):
        val = str(id or "")
        video, _, sub = val.partition("|")
        headers = {"User-Agent": self.UA, "Referer": self.REFERER}
        if "getvddr" in video:
            try:
                r = self.net.req(video, {"timeout": TIMEOUT, "headers": headers})
                if not r.get("error"):
                    data = json.loads(r.get("content") or "{}")
                    real = data.get("url") or data.get("data", {}).get("url") if isinstance(data.get("data"), dict) else data.get("url")
                    if real:
                        video = str(real)
            except Exception:
                pass
        return {"parse": 0, "url": video, "header": json.dumps(headers), "jx": "", "playUrl": ""}

    # ---------- 入口：搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        wd = str(key or "").strip()
        n = int(str(pg or 1))
        if not wd:
            return {"list": [], "page": n, "pagecount": n, "limit": 0}
        url = self.SEARCH + quote(wd) + "&post_type=post"
        html = self._get(url)
        items = []
        for art in _select(html, "div#container article"):
            h2 = _select(art, "h2")
            name = _text(h2[0]) if h2 else ""
            links = _select(art, "a")
            href = _attr(links[0], "href") if links else ""
            if not href or not name:
                continue
            cats = _select(art, "li.meta_categories")
            remarks = _text(cats[0]) if cats else ""
            items.append({"vod_id": href, "vod_name": name,
                          "vod_pic": self.BASE + "favicon-32x32.png", "vod_remarks": remarks})
        return self.page(items, n, 20)
