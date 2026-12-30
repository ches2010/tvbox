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
    tok = str(tok or "").strip()
    if not tok:
        return []
    m = re.match(r"^([a-zA-Z][a-zA-Z0-9]*)?(#([\w-]+))?(\.([\w-]+))?(\[([\w-]+)\^=([^\]]+)\])?$", tok)
    if not m:
        return []
    tag, _h, idd, _d, cls, _b, attr_name, attr_val = m.groups()
    tag = tag or "[a-zA-Z][a-zA-Z0-9]*"
    out = []
    for mm in re.finditer(r"<(" + tag + r")\b([^>]*)>", str(html or ""), re.I):
        if idd and _attr(mm.group(0), "id") != idd:
            continue
        if cls and cls not in _attr(mm.group(0), "class").split():
            continue
        if attr_name and not _attr(mm.group(0), attr_name).startswith(attr_val):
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


MEDIA_RE = re.compile(r"\.(m3u8|mp4|flv|mkv|avi|ts|mov|wmv)(\?|$)", re.I)


def is_video_format(url):
    return bool(MEDIA_RE.search(str(url or ""))) or ("m3u8" in str(url)) or ("mp4" in str(url))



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
    """简篇（JianPian）— api2.rinhome.com，豌豆荚渠道的 JSON API 站。

    来源：jar/XYQ.jar → com.github.catvod.spider.JianPian（反编译完整）。
    - API 根默认 https://api2.rinhome.com，ext 非空时覆盖（Java: init → f76 = str）；
    - 请求头：User-Agent: jianpian-android/365，JPAUTH: n6wrYkef3DDRjHeiQqimMJyoInZ6VNBUnyzDaOGZ4Jfx；
    - 封面/图片地址后拼 @Headers={"User-Agent":"jianpian-version365","Referer":"www.jianpianapp.com"}；
    - homeContent：固定分类「全部&电影&电视剧&动漫&综艺」→「0&1&2&3&4」，filter 为真时回空 filters；
    - categoryContent：GET /api/crumb/list?area=0&code=unknown66e77c26fa3b1b31&category_id=<分类>
      &year=0&limit=24&channel=wandoujia&page=<页码>&sort=hot&type=0；
      data[] → vod_id = <id>$$$<title>$$$<封面>，vod_remarks 取 episodes_count，
      为空时回落 playlist.title；
    - homeVideoContent：GET /api/tag/hand?code=unknown66e77c26fa3b1b31&channel=wandoujia，
      取 data[0].video[]，字段同分类；
    - searchContent：GET /api/video/search?page=1&key=<关键词>，
      封面取 thumbnail、副标题取 mask；
    - detailContent：vod_id 是「id$$$名称$$$封面」三段式；
      GET /api/node/detail?channel=wandoujia&id=<id> →
      year.title/area.title/actors[].name/description；
      线路：有 m3u8_downlist → 「边下边播超清版」，集名 title、播放值 "tvbox-xg:"+url；
            有 new_m3u8_list → 「在线点播普清版」，集名 title、播放值 url；
    - playerContent：已是视频格式且 http 开头 → parse=1 + jx=1 交 App；否则 parse=0 原样交出。
    """

    API_DEFAULT = "https://api2.rinhome.com"
    UA = "jianpian-android/365"
    JPAUTH = "n6wrYkef3DDRjHeiQqimMJyoInZ6VNBUnyzDaOGZ4Jfx"
    CODE = "unknown66e77c26fa3b1b31"
    CLASS_NAMES = "全部&电影&电视剧&动漫&综艺".split("&")
    CLASS_IDS = "0&1&2&3&4".split("&")
    MAX_PAGE = 2147483647

    def __init__(self):
        self.net = None
        self.api = self.API_DEFAULT

    def init(self, extend=""):
        ext = str(extend or "").strip()
        if ext:
            self.api = ext.rstrip("/")

    def _headers(self):
        return {"User-Agent": self.UA, "JPAUTH": self.JPAUTH}

    def _get_json(self, url):
        resp = self.net.req(url, {"timeout": TIMEOUT, "headers": self._headers()})
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp["error"], url))
        if (resp.get("code") or 0) >= 400:
            raise RuntimeError("HTTP %s: %s" % (resp.get("code"), url))
        try:
            return json.loads(resp.get("content") or "")
        except Exception:
            raise RuntimeError("JSON 解析失败: %s" % url)

    @staticmethod
    def _img(url):
        if not url:
            return ""
        headers = {"User-Agent": "jianpian-version365", "Referer": "www.jianpianapp.com"}
        return url + "@Headers=" + json.dumps(headers, ensure_ascii=False)

    @staticmethod
    def _item(it):
        title = str(it.get("title") or "")
        path = str(it.get("path") or "")
        vid = "%s$$$%s$$$%s" % (it.get("id"), title, Spider._img(path))
        remarks = str(it.get("episodes_count") or "")
        if not remarks:
            playlist = it.get("playlist") if isinstance(it.get("playlist"), dict) else {}
            remarks = str(playlist.get("title") or "")
        return {"vod_id": vid, "vod_name": title, "vod_pic": Spider._img(path),
                "vod_remarks": remarks}

    # ================= 入口：分类 =================
    def homeContent(self, filter):
        classes = [{"type_id": i, "type_name": n} for i, n in zip(self.CLASS_IDS, self.CLASS_NAMES)]
        result = {"class": classes}
        if filter:
            result["filters"] = {}
        return result

    def categoryContent(self, tid, pg, filter, extend):
        n = int(str(pg or 1))
        ex = extend if isinstance(extend, dict) else {}
        url = ("%s/api/crumb/list?area=0&code=%s&category_id={cateId}&year=0&limit=24"
               "&channel=wandoujia&page=%d&sort=hot&type=0" % (self.api, self.CODE, n))
        for k, v in ex.items():
            if str(v):
                url = url.replace("{" + str(k) + "}", str(v))
        url = re.sub(r"\\{cateId\\}", str(tid), url)
        data = self._get_json(url).get("data") or []
        items = [self._item(it) for it in data if isinstance(it, dict)]
        return {"list": items, "page": n, "pagecount": self.MAX_PAGE,
                "limit": len(items), "total": self.MAX_PAGE}

    # ================= 入口：首页推荐 =================
    def homeVideoContent(self):
        url = "%s/api/tag/hand?code=%s&channel=wandoujia" % (self.api, self.CODE)
        data = self._get_json(url).get("data") or []
        videos = []
        if data and isinstance(data[0], dict):
            videos = data[0].get("video") or []
        return {"list": [self._item(it) for it in videos if isinstance(it, dict)]}

    # ================= 入口：搜索 =================
    def searchContent(self, key, quick, pg="1"):
        wd = str(key or "").strip()
        n = int(str(pg or 1))
        if not wd:
            return {"list": [], "page": n, "pagecount": n, "limit": 0}
        url = "%s/api/video/search?page=1&key=%s" % (self.api, quote(wd))
        data = self._get_json(url).get("data") or []
        items = []
        for it in data:
            if not isinstance(it, dict):
                continue
            items.append({"vod_id": "%s$$$%s$$$%s" % (it.get("id"), it.get("title"),
                                                      self._img(it.get("thumbnail"))),
                          "vod_name": str(it.get("title") or ""),
                          "vod_pic": self._img(it.get("thumbnail")),
                          "vod_remarks": str(it.get("mask") or "")})
        return self.page(items, n, 20)

    # ================= 入口：详情 =================
    def detailContent(self, ids):
        result = []
        for vid in ids:
            parts = str(vid).split("$$$")
            node_id = parts[0] if parts else ""
            name = parts[1] if len(parts) > 1 else ""
            pic = parts[2] if len(parts) > 2 else ""
            url = "%s/api/node/detail?channel=wandoujia&id=%s" % (self.api, quote(node_id))
            data = self._get_json(url).get("data") or {}
            year = (data.get("year") or {}).get("title") if isinstance(data.get("year"), dict) else ""
            area = (data.get("area") or {}).get("title") if isinstance(data.get("area"), dict) else ""
            actors = [a.get("name") for a in (data.get("actors") or []) if isinstance(a, dict)]
            vod = {"vod_id": vid, "vod_name": name, "vod_pic": pic,
                   "vod_year": str(year or ""), "vod_area": str(area or ""),
                   "vod_actor": ", ".join(str(a) for a in actors),
                   "vod_content": str(data.get("description") or ""),
                   "type_name": "", "vod_remarks": "", "vod_director": "",
                   "vod_play_from": "", "vod_play_url": ""}
            froms, urls = [], []
            down = data.get("m3u8_downlist")
            if isinstance(down, list) and down:
                eps = []
                for ep in down:
                    if not isinstance(ep, dict):
                        continue
                    title = str(ep.get("title") or "")
                    u = str(ep.get("url") or "")
                    if u:
                        eps.append("%s$tvbox-xg:%s" % (title, u))
                if eps:
                    froms.append("边下边播超清版")
                    urls.append("#".join(eps))
            online = data.get("new_m3u8_list")
            if isinstance(online, list) and online:
                eps = []
                for ep in online:
                    if not isinstance(ep, dict):
                        continue
                    title = str(ep.get("title") or "")
                    u = str(ep.get("url") or "")
                    if u:
                        eps.append("%s$%s" % (title, u))
                if eps:
                    froms.append("在线点播普清版")
                    urls.append("#".join(eps))
            vod["vod_play_from"] = "$$$".join(froms)
            vod["vod_play_url"] = "$$$".join(urls)
            result.append(vod)
        return {"list": result}

    # ================= 入口：播放 =================
    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "")
        if is_video_format(raw) and raw.startswith("http"):
            return {"parse": 1, "jx": "1", "url": raw}
        return {"url": raw, "parse": 0, "playUrl": ""}
