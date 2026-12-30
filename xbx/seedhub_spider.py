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
    """SeedHub — seedhub.info，PT/BT 资源站（磁力/ed2k 下载）。

    来源：jar/XYQ.jar → com.github.catvod.spider.SeedHub（反编译完整）。
    - 站点根默认 https://seedhub.info，ext 非空时覆盖（Java: init → f147 = str）；
    - homeContent：固定分类「电影&电视剧&动漫」→「1&3&2」，每个分类带 type_flag=2，
      filter 为真时回空 filters；
    - categoryContent：
        · 普通分类：站点 + /categories/<tid>/movies/（第 2 页起加 ?page=<pg>），
          条目取 `div.content div.cover`：链接 a@href、标题 a@title、
          封面 `img@src`（绝对化 + @Headers）、副标题 `li:contains(评分: )>a` 文字，
          vod_tag=folder；
        · tid 自带 movies 时（只允许第 1 页）：直接抓该页，
          封面取 `div.content>div.cover>img`，再展开 `ul.seeds li`（倒序），
          每条 vod_id = 封面alt $$$ 封面地址 $$$ 种子链接，vod_tag=file；
    - searchContent：走 Bing 站内搜 https://cn.bing.com/search?q=site:www.seedhub.cc/movies/ <关键词>，
      取 `ol#b_results li`，再逐条进详情页展开 `ul.seeds li`（Java 用 4 线程并发，
      Python 版串行，避免 App 端线程开销）；
    - detailContent：vod_id 是「名称$$$封面$$$链接」三段式；
      抓详情页取 `div.content>p.link-start>a`：
        · 不是 ed2k/magnet → type_name=其它链接、线路 SeedHub、播放值 立即播放$<详情页>；
        · 是 ed2k/magnet → type_name=磁力链接、线路 magnet、播放值 立即播放$<磁力>；
    - playerContent：tvbox / ed2k 开头 → parse=0 直接交 App，
      其它 → parse=1 并带手机 UA 头（Java 同款）。
    """

    SITE_DEFAULT = "https://seedhub.info"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/94.0.4606.54 Safari/537.36")
    MOBILE_UA = ("Mozilla/5.0 (Linux; Android 13; Xiaomi 13 Pro) AppleWebKit/537.36 "
                 "(KHTML, like Gecko) Chrome/113.0.5672.131 Mobile Safari/537.36")
    BING = "https://cn.bing.com/search?q=site:www.seedhub.cc/movies/ "
    CLASS_NAMES = ["电影", "电视剧", "动漫"]
    CLASS_IDS = ["1", "3", "2"]

    def __init__(self):
        self.net = None
        self.site = self.SITE_DEFAULT

    def init(self, extend=""):
        ext = str(extend or "").strip()
        if ext:
            self.site = ext.rstrip("/")

    def _headers(self, site=None):
        return {"User-Agent": self.UA, "Referer": (site or self.site) + "/"}

    def _get(self, url, site=None):
        resp = self.net.req(url, {"timeout": TIMEOUT, "headers": self._headers(site)})
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp["error"], url))
        if (resp.get("code") or 0) >= 400:
            raise RuntimeError("HTTP %s: %s" % (resp.get("code"), url))
        return resp.get("content") or ""

    def _abs(self, url):
        url = str(url or "").strip()
        if not url:
            return ""
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url):
            return url
        return self.site + "/" + url.lstrip("/")

    @staticmethod
    def _img(url):
        if not url:
            return ""
        return url + "@Headers=" + json.dumps({"User-Agent": Spider.UA}, ensure_ascii=False)

    # ================= 入口：分类 =================
    def homeContent(self, filter):
        classes = [{"type_id": i, "type_name": n, "type_flag": "2"}
                   for i, n in zip(self.CLASS_IDS, self.CLASS_NAMES)]
        result = {"class": classes}
        if filter:
            result["filters"] = {}
        return result

    def _seeds(self, html, pic_abs, alt):
        """展开 ul.seeds li（倒序），返回 file 型条目。"""
        out = []
        for ul in _select(html, "ul.seeds"):
            for li in reversed(_select(ul, "li")):
                links = _select(li, "a")
                if not links:
                    continue
                title = _attr(links[0], "title") or _text(links[0])
                href = _attr(links[0], "href")
                if not href:
                    continue
                out.append({"vod_tag": "file", "vod_pic": "",
                            "vod_id": "%s$$$%s$$$%s" % (alt, pic_abs, href),
                            "vod_name": title, "vod_remarks": "SeedHub"})
        return out

    def categoryContent(self, tid, pg, filter, extend):
        n = int(str(pg or 1))
        ex = extend if isinstance(extend, dict) else {}
        if "movies" in str(tid):
            if n != 1:
                return {"list": [], "page": n, "pagecount": 1, "limit": 0, "total": 0}
            html = self._get(self._abs(tid))
            covers = _select(html, "div.content>div.cover>img")
            pic = self._abs(_attr(covers[0], "src")) if covers else ""
            alt = _attr(covers[0], "alt") if covers else ""
            items = self._seeds(html, pic, alt)
            return {"list": items, "page": n, "pagecount": 1, "limit": len(items), "total": len(items)}

        path = "/categories/%s/movies/" % tid
        if n != 1:
            path += "?page=%d" % n
        for k, v in ex.items():
            if str(v):
                path = path.replace("{" + str(k) + "}", str(v))
        path = re.sub(r"\\{cateId\\}", str(tid), path)
        html = self._get(self.site + path)
        items = []
        for box in _select(html, "div.content div.cover"):
            links = _select(box, "a")
            if not links:
                continue
            href = _attr(links[0], "href")
            title = _attr(links[0], "title") or _text(links[0])
            if not href or not title:
                continue
            img = _select(box, "img")
            pic = self._abs(_attr(img[0], "src")) if img else ""
            score = _select(box, "li:contains(评分: )>a")
            items.append({"vod_tag": "folder", "vod_id": href, "vod_name": title,
                          "vod_pic": self._img(pic), "vod_remarks": _text(score[0]) if score else ""})
        return self.page(items, n, 20)

    # ================= 入口：搜索 =================
    def searchContent(self, key, quick, pg="1"):
        wd = str(key or "").strip()
        n = int(str(pg or 1))
        if not wd:
            return {"list": [], "page": n, "pagecount": n, "limit": 0}
        html = self._get(self.BING + quote(wd).replace("+", "%20"), site="https://cn.bing.com")
        items = []
        for li in _select(html, "ol#b_results li"):
            links = _select(li, "a")
            if not links:
                continue
            href = _attr(links[0], "href")
            if not href.startswith("http"):
                continue
            try:
                page = self._get(href)
            except Exception:
                continue
            covers = _select(page, "div.content>div.cover>img")
            pic = self._abs(_attr(covers[0], "src")) if covers else ""
            alt = _attr(covers[0], "alt") if covers else ""
            items.extend(self._seeds(page, pic, alt))
        return self.page(items, n, 20)

    # ================= 入口：详情 =================
    def detailContent(self, ids):
        result = []
        for vid in ids:
            parts = str(vid).strip().split("$$$")
            name = parts[0] if parts else ""
            pic = self._img(parts[1]) if len(parts) > 1 else ""
            link = self._abs(parts[2]) if len(parts) > 2 else ""
            href = ""
            if link:
                try:
                    page = self._get(link)
                    a_list = _select(page, "div.content>p.link-start>a")
                    href = _attr(a_list[0], "href") if a_list else ""
                except Exception:
                    href = ""
            if href.startswith("ed2k:") or href.startswith("magnet:"):
                type_name, play_from, play_url = "磁力链接", "magnet", "立即播放$" + href
            else:
                type_name, play_from, play_url = "其它链接", "SeedHub", "立即播放$" + link
            result.append({"vod_id": vid, "vod_name": name, "vod_pic": pic,
                           "type_name": type_name, "vod_remarks": "", "vod_content": "",
                           "vod_play_from": play_from, "vod_play_url": play_url})
        return {"list": result}

    # ================= 入口：播放 =================
    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "")
        if raw.startswith("tvbox") or raw.startswith("ed2k"):
            return {"url": raw, "parse": 0, "playUrl": ""}
        return {"url": raw, "parse": 1, "playUrl": "", "header": {"User-Agent": self.MOBILE_UA}}
