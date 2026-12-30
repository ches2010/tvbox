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
    """有来急救（m.youlai.cn）。

    来源：jar/custom_spider.jar → com.github.catvod.spider.FirstAid（明文）。
    结构：
      · 首页固定 8 类：jijiu|0..7（急救技能/家庭生活/急危重症/常见损伤/动物致伤/海洋急救/中毒急救/意外事故）
      · 分类页 {base}/{cate}（cate 可由 extend.cateId 覆盖）：
        .block100 第 idx 个 @src 作为封面；.jj-title-li 第 idx 个下的 .list-br3 各 a →
        vod_id=base+href、vod_name=a 文本、vod_pic=封面
      · 详情：.video-title.h1-title、.video-cover.list-flex-in img@src、span.doc-name（演员）、
        .img-text-con（简介）、#video source@src（回退 #video@src）；线路「Qile」单集 = 名$地址
      · 播放：url=str2（不设定 parse）
      · 搜索：/cse/search?q=… → .search-video-li.list-br2（a、h5.line-clamp1、dt.logo-bg img）
    """

    BASE = "https://m.youlai.cn"
    CLASSES = [
        ("jijiu|0", "急救技能"), ("jijiu|1", "家庭生活"), ("jijiu|2", "急危重症"),
        ("jijiu|3", "常见损伤"), ("jijiu|4", "动物致伤"), ("jijiu|5", "海洋急救"),
        ("jijiu|6", "中毒急救"), ("jijiu|7", "意外事故"),
    ]
    HEADERS = {
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
    }

    def __init__(self):
        self.net = None

    def init(self, extend=None):
        pass

    def _get(self, url):
        r = self.net.req(url, {"timeout": TIMEOUT, "headers": dict(self.HEADERS)})
        if r.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (r.get("error"), url))
        code = r.get("code") or 0
        c = r.get("content")
        if isinstance(c, (bytes, bytearray)):
            c = bytes(c).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return c or ""

    def homeContent(self, filter):
        return {"class": [{"type_id": t, "type_name": n} for t, n in self.CLASSES]}

    def categoryContent(self, tid, pg, filter, extend):
        parts = str(tid).split("|")
        cate = parts[0] if parts else ""
        idx = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
        ext = extend or {}
        if ext.get("cateId"):
            cate = str(ext.get("cateId"))
        html = self._get(self.BASE + "/" + cate)
        blocks = _select(html, ".block100")
        pic = ""
        if blocks and idx < len(blocks):
            src = _attr(blocks[idx], "src")
            pic = ("https:" + src) if src.startswith("//") else src
        titles = _select(html, ".jj-title-li")
        items = []
        if titles and idx < len(titles):
            for box in _select(titles[idx], ".list-br3"):
                a = _select(box, "a")
                if not a:
                    continue
                href = _attr(a[0], "href")
                if href:
                    items.append({"vod_id": self.BASE + href, "vod_name": _text(a[0]), "vod_pic": pic})
        return {"list": items, "page": 1, "pagecount": 1, "limit": len(items), "total": len(items)}

    def detailContent(self, ids):
        result = []
        for vid in ids:
            url = str(vid)
            html = self._get(url)
            t = _select(html, ".video-title.h1-title")
            name = _text(t[0]) if t else ""
            cov = _select(html, ".video-cover.list-flex-in img")
            pic = _attr(cov[0], "src") if cov else ""
            doc = _select(html, "span.doc-name")
            actor = _text(doc[0]) if doc else ""
            con = _select(html, ".img-text-con")
            content = _text(con[0]) if con else ""
            src = ""
            for s in _select(html, "#video source"):
                src = _attr(s, "src")
                if src:
                    break
            if not src:
                v = _select(html, "#video")
                src = _attr(v[0], "src") if v else ""
            result.append({
                "vod_id": url,
                "vod_name": name,
                "vod_pic": pic,
                "vod_actor": actor,
                "vod_area": "中国",
                "vod_content": content,
                "vod_play_from": "Qile",
                "vod_play_url": "%s$%s" % (name or "播放", src),
            })
        return {"list": result}

    def playerContent(self, flag, id, vipFlags):
        return {"parse": 0, "url": str(id or ""), "header": json.dumps(self.HEADERS), "jx": "", "playUrl": ""}

    def searchContent(self, key, quick, pg="1"):
        html = self._get(self.BASE + "/cse/search?q=" + quote(str(key or "")))
        items = []
        for box in _select(html, ".search-video-li.list-br2"):
            a = _select(box, "a")
            if not a:
                continue
            href = _attr(a[0], "href")
            h5 = _select(box, "h5.line-clamp1")
            name = _text(h5[0]) if h5 else _text(a[0])
            img = _select(box, "dt.logo-bg img")
            pic = _attr(img[0], "src") if img else ""
            if pic and not pic.startswith("https"):
                pic = "https:" + pic
            if href:
                items.append({"vod_id": self.BASE + href if href.startswith("/") else href,
                              "vod_name": name, "vod_pic": pic})
        return self.page(items, int(str(pg or 1)), 20)
