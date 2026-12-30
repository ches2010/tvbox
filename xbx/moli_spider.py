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
    """HDmoli（hdmoli.com），来源 jar/pg23_spider.jar → com.github.catvod.spider.Moli。

    站点是苹果CMS/FeifeiCMS 的 myui 模板：
      · 首页/分类：div.myui-vodlist__box → a.myui-vodlist__thumb(href/title) + img + span.pic-text
      · 分类：/mlist/index<tid>.html（第 2 页起 /mlist/index<tid>-<page>.html）
      · 详情：/movie/index<id>.html → .myui-content__detail h1、p.data（分类/年份/地区/演员/导演）
      · 播放：站点已改为网盘资源（div.resource-picker 里 button[data-url]），无直链
      · 搜索：/search.php?searchkey=<key>，列表为 ul#searchList li
    """

    BASE = "https://www.hdmoli.com"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")

    def __init__(self):
        self.net = None

    def init(self, extend=None):
        pass

    @property
    def headers(self):
        return {"User-Agent": self.UA, "Referer": self.BASE + "/"}

    # ---------- 底层 ----------
    def _get(self, url):
        r = self.net.req(url, {"timeout": TIMEOUT, "headers": dict(self.headers)})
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
    def _cards(html, item_sel="div.myui-vodlist__box"):
        items = []
        for box in _select(html, item_sel):
            a = _select(box, "a.myui-vodlist__thumb")
            if not a:
                a = _select(box, "a")
            if not a:
                continue
            href = _attr(a[0], "href")
            if not href:
                continue
            name = _attr(a[0], "title") or _text(a[0])
            img = _select(a[0], "img")
            pic = ""
            if img:
                pic = _attr(img[0], "src") or _attr(img[0], "data-src") or _attr(img[0], "data-original")
            span = _select(a[0], "span.pic-text")
            remark = _text(span[0]) if span else ""
            if not name:
                h3 = _select(box, "h3.title")
                name = _text(h3[0]) if h3 else ""
            items.append({"vod_id": href, "vod_name": name, "vod_pic": pic,
                          "vod_remarks": remark})
        return items

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        html = self._get(self.BASE + "/")
        classes = []
        seen = set()
        for a in _select(html, "a"):
            href = _attr(a, "href")
            if "/mlist/index" not in href and "mlist" not in href:
                continue
            if href in seen:
                continue
            seen.add(href)
            m = re.search(r"/mlist/index(\d+)\.html", href)
            if not m:
                continue
            classes.append({"type_id": m.group(1), "type_name": _text(a)})
        return {"class": classes, "list": self._cards(html)}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        url = "%s/mlist/index%s.html" % (self.BASE, str(tid))
        if str(pg) != "1":
            url = "%s/mlist/index%s-%s.html" % (self.BASE, str(tid), str(pg))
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
            url = vid if vid.startswith("http") else self.BASE + "/" + vid.lstrip("/")
            html = self._get(url)
            h1 = _select(html, ".myui-content__detail h1")
            name = _text(h1[0]) if h1 else ""
            pic = ""
            img = _select(html, ".myui-panel a img")
            if img:
                pic = _attr(img[0], "src") or _attr(img[0], "data-original") or ""
            year = area = type_name = actor = director = desc = ""
            for p in _select(html, ".myui-content__detail p.data"):
                txt = _text(p)
                if "分类：" in txt:
                    type_name = txt.split("分类：", 1)[1].split()[0] if txt.split("分类：", 1)[1] else ""
                if "年份：" in txt:
                    m = re.search(r"年份：\s*(\d{4})", txt)
                    if m:
                        year = m.group(1)
                if "地区：" in txt:
                    area = txt.split("地区：", 1)[1].strip()
            actor_box = _select(html, "#actor-list")
            if actor_box:
                actor = _text(actor_box[0]).replace("演员：", "")
            for p in _select(html, ".myui-content__detail p.data"):
                t = _text(p)
                if t.startswith("导演") or "导演：" in t:
                    director = t.split("导演：", 1)[-1].strip()
            md = re.search(r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']*)["\']',
                           html, re.I)
            if md:
                desc = md.group(1)
            # 站点已改为网盘资源：div.resource-picker 里的 button[data-url]
            clouds = []
            for b in _select(html, "button.resource-option"):
                cname = _attr(b, "data-name")
                curl = _attr(b, "data-url")
                if curl:
                    clouds.append("%s$%s" % (cname or "网盘", curl))
            if not clouds:
                for m in re.finditer(r'data-name="([^"]*)"\s+data-url="([^"]*)"', html):
                    clouds.append("%s$%s" % (m.group(1) or "网盘", m.group(2)))
            result.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": pic,
                "type_name": type_name,
                "vod_year": year,
                "vod_area": area,
                "vod_actor": actor,
                "vod_director": director,
                "vod_content": desc,
                "vod_play_from": "网盘" if clouds else "",
                "vod_play_url": "#".join(clouds),
            })
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        url = str(id or "")
        if "$" in url:
            url = url.split("$", 1)[1]
        return {"parse": 0, "url": url, "header": json.dumps(self.headers),
                "jx": "", "playUrl": ""}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        url = "%s/search.php?searchkey=%s" % (self.BASE, quote(str(key or "")))
        html = self._get(url)
        items = self._cards(html, "ul#searchList li")
        if not items:
            # 兜底：其它模板变体
            for box in _select(html, "ul#searchList li"):
                a = _select(box, "a")
                if not a:
                    continue
                href = _attr(a[0], "href")
                if not href:
                    continue
                img = _select(box, "img")
                items.append({"vod_id": href, "vod_name": _attr(a[0], "title") or _text(a[0]),
                              "vod_pic": _attr(img[0], "src") if img else "",
                              "vod_remarks": ""})
        return {"list": items, "page": 1, "pagecount": 1, "limit": len(items) or 20,
                "total": len(items)}
