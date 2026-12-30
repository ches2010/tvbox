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
    """博看听书（bookan.com.cn），来源 jar/spider.jar → com.github.catvod.spider.TingBokan。"""

    LIST = "https://api.bookan.com.cn/voice/book/list"
    UNITS = "https://api.bookan.com.cn/voice/album/units"
    SEARCH = "https://es.bookan.com.cn/api/v3/voice/book"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36")
    INSTANCE = "25304"
    NAMES = ["故事会", "儿童文学", "少年读物", "文艺少年", "青春励志", "个人提升",
             "育儿心经", "心理哲学", "家庭健康", "历史小说", "科技科普"]
    IDS = ["1303", "1304", "1305", "1306", "1307", "1308", "1309", "1310",
           "1311", "1312", "1313"]

    def __init__(self):
        self.net = None

    def init(self, extend=None):
        pass

    @property
    def headers(self):
        return {"User-Agent": self.UA}

    # ---------- 底层 ----------
    def _get_json(self, url):
        r = self.net.req(url, {"timeout": TIMEOUT, "headers": self.headers})
        if r.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (r.get("error"), url))
        code = r.get("code") or 0
        c = r.get("content")
        if isinstance(c, (bytes, bytearray)):
            c = bytes(c).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        try:
            return json.loads(c or "{}")
        except Exception:
            raise RuntimeError("JSON 解析失败: %s" % url)

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        classes = [{"type_id": i, "type_name": n}
                   for i, n in zip(self.IDS, self.NAMES)]
        return {"class": classes, "list": []}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        num = int(str(pg)) if str(pg).isdigit() else 1
        url = ("%s?instance_id=%s&page=%d&category_id=%s&num=24"
               % (self.LIST, self.INSTANCE, num, str(tid)))
        data = self._get_json(url)
        if data.get("code", -1) != 0:
            return {"list": [], "page": num, "pagecount": num, "limit": 24, "total": 0}
        d = data.get("data") or {}
        items = []
        for it in (d.get("list") or []):
            if not isinstance(it, dict):
                continue
            name = it.get("name") or ""
            extra = it.get("extra") or {}
            items.append({"vod_id": "%s@%s" % (it.get("id"), name),
                          "vod_name": name,
                          "vod_pic": it.get("cover") or "",
                          "vod_remarks": (extra.get("author") if isinstance(extra, dict) else "") or ""})
        last = d.get("last_page") or num
        return {"list": items, "page": num, "pagecount": last, "limit": 24,
                "total": last * 24}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        result = []
        for vid in ids:
            vid = str(vid)
            parts = vid.split("@")
            album = parts[0]
            name = parts[1] if len(parts) > 1 else ""
            eps = []
            remarks = ""
            page = 1
            while True:
                url = ("%s?album_id=%s&page=%d&num=200&order=1"
                       % (self.UNITS, album, page))
                data = self._get_json(url)
                if data.get("code", -1) != 0:
                    break
                d = data.get("data") or {}
                last = d.get("last_page") or 1
                lst = d.get("list") or []
                if page == 1 and lst and isinstance(lst[0], dict):
                    remarks = "更新于 " + str(lst[0].get("updated_at") or "")
                for it in lst:
                    if isinstance(it, dict):
                        eps.append("%s$%s" % (it.get("title") or "", it.get("file") or ""))
                page += 1
                if page > last or page > 200:
                    break
            result.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": "",
                "vod_remarks": remarks,
                "vod_play_from": "博看听书",
                "vod_play_url": "#".join(eps),
            })
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        return {"parse": 0, "url": str(id or ""), "header": json.dumps(self.headers),
                "jx": "", "playUrl": ""}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        kw = str(key or "").strip()
        if not kw:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 20, "total": 0}
        url = ("%s?instanceId=%s&keyword=%s&pageNum=1&limitNum=20"
               % (self.SEARCH, self.INSTANCE, quote(kw)))
        data = self._get_json(url)
        items = []
        if data.get("code", -1) == 0:
            for it in ((data.get("data") or {}).get("list") or []):
                if not isinstance(it, dict):
                    continue
                name = it.get("name") or ""
                extra = it.get("extra")
                author = ""
                if isinstance(extra, dict):
                    author = extra.get("author") or ""
                if not author:
                    author = it.get("press") or ""
                items.append({"vod_id": "%s@%s" % (it.get("id"), name),
                              "vod_name": name,
                              "vod_pic": it.get("cover") or "",
                              "vod_remarks": author})
        return {"list": items, "page": 1, "pagecount": 1, "limit": len(items) or 20,
                "total": len(items)}
