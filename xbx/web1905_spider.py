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
    """1905电影网（www.1905.com），来源 jar/spider.jar → com.github.catvod.spider.Web1905。

    播放走 profile.m1905.com 的签名接口：sign = SHA1("cid=..&expiretime=..&nonce=..&page=..
    &playerid=..&type=hls&uuid=...dde3d61a0411511d")，再按 uhd→hd→sd 取流。
    """

    BASE = "https://www.1905.com"
    UA = ("Mozilla/5.0 (Linux; Android 17; PKG110 Build/UKQ1.231108.001) "
          "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.8127.92 Mobile Safari/537.36")
    CLASSES = [("", "电影"), ("922", "微电影"), ("927", "记录片"),
               ("586", "晚会"), ("178", "独家"), ("1024", "综艺")]

    def __init__(self):
        self.net = None

    def init(self, extend=None):
        pass

    @property
    def headers(self):
        return {"User-Agent": self.UA, "Referer": self.BASE + "/",
                "Accept": "application/json, text/plain, */*"}

    # ---------- 底层 ----------
    def _get(self, url, headers=None):
        r = self.net.req(url, {"timeout": TIMEOUT, "headers": dict(headers or self.headers)})
        if r.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (r.get("error"), url))
        code = r.get("code") or 0
        c = r.get("content")
        if isinstance(c, (bytes, bytearray)):
            c = bytes(c).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return c or ""

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        classes = [{"type_id": t, "type_name": n} for t, n in self.CLASSES]
        return {"class": classes, "list": []}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        url = ("%s/m/api/loadpage/vodlist/?o=3&catid=%s&order=3&page=%s"
               % (self.BASE, str(tid), str(pg)))
        text = self._get(url)
        try:
            data = json.loads(text)
        except Exception:
            raise RuntimeError("JSON 解析失败: %s" % url)
        items = []
        for it in (data.get("list") or []):
            if not isinstance(it, dict):
                continue
            items.append({"vod_id": str(it.get("contentid") or ""),
                          "vod_name": it.get("title") or "",
                          "vod_pic": it.get("thumb") or "",
                          "vod_remarks": str(it.get("score") or "")})
        try:
            num = int(str(pg))
        except Exception:
            num = 1
        return {"list": items, "page": num,
                "pagecount": num if len(items) < 20 else num + 1,
                "limit": len(items) or 20, "total": len(items)}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        result = []
        for vid in ids:
            vid = str(vid)
            url = ("%s/api/content/?m=Vod&a=getVodSidebar&id=%s&fomat=json"
                   % (self.BASE, vid))
            text = self._get(url)
            try:
                data = json.loads(text)
            except Exception:
                raise RuntimeError("JSON 解析失败: %s" % url)
            name = data.get("title") or ""
            eps = []
            if name or vid:
                eps.append("%s$%s" % (name or "播放", vid))
            info = data.get("info")
            if isinstance(info, dict):
                for sd in (info.get("series_data") or []):
                    if isinstance(sd, dict):
                        eps.append("%s$%s" % (sd.get("title") or "播放",
                                              sd.get("contentid") or ""))
            result.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": data.get("thumb") or "",
                "vod_remarks": data.get("commendreason") or "",
                "vod_content": data.get("description") or "",
                "vod_director": data.get("direct") or "",
                "vod_actor": data.get("starring") or "",
                "vod_play_from": "1905",
                "vod_play_url": "#".join(eps),
            })
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        import hashlib
        import time
        import uuid as _uuid
        cid = str(id or "")
        now = int(time.time())
        expire = now + 600
        uid = str(_uuid.uuid4())
        playerid = uid.replace("-", "")[5:20]
        page_raw = "%s/vod/play/%s.shtml" % (self.BASE, cid)
        page_enc = page_raw.replace(":", "%3A").replace("/", "%2F")
        sign_src = ("cid=%s&expiretime=%d&nonce=%d&page=%s&playerid=%s"
                    "&type=hls&uuid=%s.dde3d61a0411511d"
                    % (cid, expire, now, page_enc, playerid, uid))
        sign = hashlib.sha1(sign_src.encode("utf-8")).hexdigest()
        url = ("https://profile.m1905.com/mvod/getVideoinfo.php?nonce=%d"
               "&expiretime=%d&cid=%s&uuid=%s&playerid=%s"
               "&page=https%%3A%%2F%%2Fwww.1905.com%%2Fvod%%2Fplay%%2F%s.shtml"
               "&type=hls&signature=%s&callback="
               % (now, expire, cid, uid, playerid, cid, sign))
        text = self._get(url).replace("(", "").replace(")", "")
        try:
            data = (json.loads(text).get("data") or {})
        except Exception:
            raise RuntimeError("播放信息解析失败: %s" % cid)
        signs = data.get("sign") or {}
        quality = data.get("quality") or {}
        paths = data.get("path") or {}
        q = ""
        for cand in ("uhd", "hd", "sd"):
            if cand in signs:
                q = cand
                break
        if not q:
            return {"parse": 0, "url": "", "msg": "未找到可用清晰度", "playUrl": ""}
        host = (quality.get(q) or {}).get("host") or ""
        path = (paths.get(q) or {}).get("path") or ""
        sig = (signs.get(q) or {}).get("sign") or ""
        return {"parse": 0, "url": host + sig + path, "header": json.dumps(self.headers),
                "jx": "", "playUrl": ""}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        url = "%s/search/index-p-type-all-q-%s.html" % (self.BASE, quote(str(key or "")))
        html = self._get(url)
        items = []
        seen = set()
        for box in _select(html, "div.movie_box > div > div"):
            a = _select(box, "div > ul > li.paly-tab-icon > a")
            href = _attr(a[0], "href") if a else ""
            if not href:
                continue
            m = re.search(r"play/(.*?)\.sh", href)
            if m:
                href = m.group(1)
            if not href or href in seen:
                continue
            img = _select(box, "div > div.movie-pic > a > img")
            name = _attr(img[0], "alt") if img else ""
            pic = _attr(img[0], "src") if img else ""
            if not name and not pic:
                continue
            seen.add(href)
            items.append({"vod_id": href, "vod_name": name, "vod_pic": pic,
                          "vod_remarks": ""})
        return {"list": items, "page": 1, "pagecount": 1, "limit": len(items) or 20,
                "total": len(items)}
