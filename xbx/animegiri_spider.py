"""TVBox 站点源 — GirigiriLove（m3u8.girigirilove.com）— CatVodSpider Python 爬虫（jar: spider.jar → AnimeGiri）。"""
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
    """GirigiriLove（m3u8.girigirilove.com），来源 jar/spider.jar → com.github.catvod.spider.AnimeGiri。

    站点是一个 macCMS 风格的 JSON 接口（2027-01-01 实测通过）：
      · 首页推荐 /api.php/App2/likeList → {"code":1,"info":[{vod_id,vod_name,vod_pic,vod_remarks}]}
      · 分类列表 /api.php/Vod/get_list?type_id=&offset=&limit=20
            → {"code":1,"info":{total,limit,rows[]}}；offset=(pg-1)*20
      · 详情     /api.php/Vod/get_detail?vod_id= → info{vod_name,vod_pic,vod_class,vod_year,vod_area,
            vod_actor,vod_director,vod_content,vod_play_from,vod_play_url}
            其中 vod_play_from 形如 "chs"，vod_play_url 形如 "01$https://…/playlist.m3u8#02$…"
      · 搜索     /api.php/Vod/get_list?offset=0&limit=24&vod_name={kw}
    封面若不以 http 开头则补 https://jpg.girigirilove.com/ 前缀（实测 m3u8 主机会 404）；播放为 m3u8 直链。
    """

    API = "https://m3u8.girigirilove.com"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36")
    CLASSES = [("2", "日番"), ("3", "美番"), ("20", "真人番剧"),
               ("21", "剧场版"), ("24", "BD副音轨"), ("26", "演唱会及其他")]

    def __init__(self):
        self.net = None

    def init(self, extend=""):
        ext = str(extend or "").strip()
        if ext:
            part = ext.split("$$$")[0].strip()
            if part.startswith("http") and len(part) > 7:
                self.API = part.rstrip("/")

    @property
    def headers(self):
        return {"User-Agent": self.UA,
                "Accept": "application/json, text/plain, */*",
                "Accept-Language": "zh-CN,zh;q=0.9",
                "Referer": "https://girigirilove.com/"}

    def _get(self, path):
        url = path if path.startswith("http") else self.API + path
        resp = self.net.req(url, {"timeout": TIMEOUT, "headers": dict(self.headers)})
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp.get("error"), url))
        code = resp.get("code") or 0
        content = resp.get("content")
        if isinstance(content, (bytes, bytearray)):
            content = bytes(content).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        try:
            root = json.loads(content or "{}")
        except Exception:
            raise RuntimeError("响应不是 JSON: %s" % url)
        if int(root.get("code") or 0) != 1:
            raise RuntimeError("接口返回 code=%s msg=%s" % (root.get("code"), root.get("msg")))
        return root

    PIC_HOST = "https://jpg.girigirilove.com/"

    def _pic(self, pic):
        pic = str(pic or "")
        if pic and not pic.startswith("http"):
            pic = self.PIC_HOST + pic.lstrip("/")
        return pic

    def _rows(self, rows):
        out = []
        for it in (rows or []):
            out.append({"vod_id": str(it.get("vod_id") or ""),
                        "vod_name": str(it.get("vod_name") or ""),
                        "vod_pic": self._pic(it.get("vod_pic")),
                        "vod_remarks": str(it.get("vod_remarks") or "")})
        return out

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        return {"class": [{"type_id": k, "type_name": v} for k, v in self.CLASSES]}

    def homeVideoContent(self):
        root = self._get("/api.php/App2/likeList")
        return {"list": self._rows(root.get("info"))}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        n = max(1, int(str(pg or 1)))
        root = self._get("/api.php/Vod/get_list?type_id=%s&offset=%d&limit=20"
                         % (quote(str(tid)), (n - 1) * 20))
        info = root.get("info") or {}
        total = int(info.get("total") or 0)
        limit = int(info.get("limit") or 20) or 20
        items = self._rows(info.get("rows"))
        pages = (total + limit - 1) // limit if total else 1
        return {"list": items, "page": n, "pagecount": max(1, pages), "limit": limit}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        kw = str(key or "").strip()
        if not kw:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0}
        n = max(1, int(str(pg or 1)))
        root = self._get("/api.php/Vod/get_list?offset=%d&limit=24&vod_name=%s"
                         % ((n - 1) * 24, quote(kw)))
        info = root.get("info") or {}
        total = int(info.get("total") or 0)
        items = self._rows(info.get("rows"))
        pages = (total + 23) // 24 if total else 1
        return {"list": items, "page": n, "pagecount": max(1, pages), "limit": 24}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        result = []
        for vid in (ids or []):
            vid = str(vid or "").strip()
            if not vid:
                continue
            info = self._get("/api.php/Vod/get_detail?vod_id=" + quote(vid)).get("info") or {}
            froms = str(info.get("vod_play_from") or "").strip()
            urls = str(info.get("vod_play_url") or "").strip()
            vod = {
                "vod_id": vid,
                "vod_name": str(info.get("vod_name") or ""),
                "vod_pic": self._pic(info.get("vod_pic")) or DEFAULT_PIC,
                "vod_year": str(info.get("vod_year") or ""),
                "vod_area": str(info.get("vod_area") or ""),
                "vod_actor": str(info.get("vod_actor") or ""),
                "vod_director": str(info.get("vod_director") or ""),
                "vod_content": _text(info.get("vod_content") or ""),
                "type_name": str(info.get("vod_class") or ""),
                "vod_remarks": str(info.get("vod_remarks") or ""),
                "vod_play_from": froms,
                "vod_play_url": urls,
            }
            if not urls:
                vod["vod_remarks"] = (vod["vod_remarks"] + " 无播放源").strip()
            result.append(vod)
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        url = str(id or "").strip()
        if not url:
            return {"parse": 0, "msg": "播放 id 为空"}
        if not url.startswith("http"):
            url = self.API + "/" + url.lstrip("/")
        return {"parse": 0, "url": url,
                "header": {"User-Agent": self.UA, "Referer": "https://girigirilove.com/"}}
