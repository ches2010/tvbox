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

import time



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
    """哔哩（Bili）— 走 bilibili 官方 Web API 的搜索/详情/播放。

    来源：jar/XYQ.jar → com.github.catvod.spider.Bili（反编译完整）。
    接口：
      - 搜索/分类：GET https://api.bilibili.com/x/web-interface/search/type?search_type=video&keyword=<kw>&page=<pg>
        （分类入口把 ext 里的 tid 当关键词，其余 extend 键逐个 &k=v 追加）；
        返回 code!=0 时清 Cookie 重试一次（Java 同款）；
      - 详情：GET https://api.bilibili.com/x/web-interface/view?aid=<aid>
        → title/pic/tname/duration/desc/pages[]，分集名 = part（$ 和 # 换成 _），
        播放值 = <aid>+ <cid>，线路名固定「B站」；
      - 播放：GET https://api.bilibili.com/x/player/playurl?avid=<aid>&cid= <cid>&qn=120&fourk=1
        → data.durl[0].url，parse=0，并带 UA + Referer=https://www.bilibili.com；
      - homeContent：直接用 ext（JSON 或 http/clan:// 拉取的 JSON）里的 classes / filter；
      - homeVideoContent：固定关键词「窗 白噪音」的搜索结果当推荐。
    Cookie：Java 用 WebView Cookie（访问一次 www.bilibili.com 后取 cookie 串）。
    Python 版用 net.getCookie(url)；ext 里可直接给 {"cookie": "..."} 覆盖。
    """

    HOST = "https://www.bilibili.com"
    SEARCH = "https://api.bilibili.com/x/web-interface/search/type?search_type=video&keyword="
    VIEW = "https://api.bilibili.com/x/web-interface/view?aid="
    PLAYURL = "https://api.bilibili.com/x/player/playurl?avid="
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/95.0.4638.54 Safari/537.36")
    RECOMMEND_KEYWORD = "窗 白噪音"
    MAX_PAGE = 2147483647

    def __init__(self):
        self.net = None
        self.ext = {}
        self.cookie = ""
        self._warmed = False

    # ================= 初始化 =================
    def init(self, extend=""):
        ext = str(extend or "").strip()
        self.ext = {}
        if not ext:
            return
        if ext.startswith("http"):
            try:
                resp = self.net.req(ext, {"timeout": TIMEOUT, "headers": {"User-Agent": self.UA}})
                self.ext = json.loads(resp.get("content") or "{}")
            except Exception:
                self.ext = {}
        elif ext.startswith("clan://"):
            return                      # 本机文件路径：App 侧已可读，这里按无 ext 处理
        else:
            try:
                self.ext = json.loads(ext)
            except Exception:
                self.ext = {}
        cookie = str(self.ext.get("cookie") or "")
        if cookie:
            self.cookie = cookie

    def _warmup(self):
        """Java 先访问一次主站再取 WebView Cookie；B 站不给 Cookie 会直接 412。"""
        if self._warmed:
            return
        self._warmed = True
        try:
            self.net.req(self.HOST, {"timeout": TIMEOUT, "headers": {"User-Agent": self.UA},
                                     "cookie": True})
        except Exception:
            pass

    def _headers(self, with_cookie=True):
        h = {"User-Agent": self.UA, "Referer": self.HOST}
        cookie = self.cookie
        if not cookie and with_cookie:
            self._warmup()
            try:
                cookie = str(self.net.getCookie(self.HOST) or "")
            except Exception:
                cookie = ""
        if cookie:
            h["Cookie"] = cookie
        return h

    def _get_json(self, url, with_cookie=True):
        resp = self.net.req(url, {"timeout": TIMEOUT, "headers": self._headers(with_cookie)})
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp["error"], url))
        if (resp.get("code") or 0) >= 400:
            raise RuntimeError("HTTP %s: %s" % (resp.get("code"), url))
        return json.loads(resp.get("content") or "{}")

    @staticmethod
    def _strip_em(html):
        """Java C0241.m957(...).m277()：去标签取纯文本（B 站标题里的 <em class="keyword">）。"""
        return re.sub(r"\s+", " ", re.sub(r"(?s)<[^>]+>", "", str(html or ""))).strip()

    @staticmethod
    def _item(it):
        pic = str(it.get("pic") or "")
        if pic.startswith("//"):
            pic = "https:" + pic
        duration = str(it.get("duration") or "")
        minutes = duration.split(":")[0] + "分钟" if duration else ""
        return {"vod_id": str(it.get("aid") or ""), "vod_name": Spider._strip_em(it.get("title")),
                "vod_pic": pic, "vod_remarks": minutes}

    # ================= 入口：分类 =================
    def homeContent(self, filter):
        result = {"class": self.ext.get("classes") or []}
        if filter and self.ext.get("filter"):
            result["filters"] = self.ext["filter"]
        return result

    def categoryContent(self, tid, pg, filter, extend):
        n = int(str(pg or 1))
        ex = extend if isinstance(extend, dict) else {}
        keyword = str(ex.get("tid") or tid or "")
        url = self.SEARCH + quote(keyword)
        for k, v in ex.items():
            if k == "tid":
                continue
            if str(v):
                url += "&%s=%s" % (k, quote(str(v)))
        url += "&page=%d" % n
        data = self._get_json(url)
        if int(data.get("code") or 0) != 0:
            self.cookie = ""
            data = self._get_json(url)
        items = [self._item(it) for it in ((data.get("data") or {}).get("result") or [])]
        pagecount = n + 1 if len(items) == 20 else n
        return {"list": items, "page": n, "pagecount": pagecount,
                "limit": 20, "total": self.MAX_PAGE}

    # ================= 入口：首页推荐 =================
    def homeVideoContent(self):
        try:
            data = self._get_json(self.SEARCH + quote(self.RECOMMEND_KEYWORD))
            if int(data.get("code") or 0) != 0:
                self.cookie = ""
                data = self._get_json(self.SEARCH + quote(self.RECOMMEND_KEYWORD))
            items = [self._item(it) for it in ((data.get("data") or {}).get("result") or [])]
        except Exception:
            items = []
        return {"list": items}

    # ================= 入口：搜索 =================
    def searchContent(self, key, quick, pg="1"):
        wd = str(key or "").strip()
        n = int(str(pg or 1))
        if not wd:
            return {"list": [], "page": n, "pagecount": n, "limit": 0}
        data = self._get_json(self.SEARCH + quote(wd) + "&page=%d" % n)
        if int(data.get("code") or 0) != 0:
            self.cookie = ""
            data = self._get_json(self.SEARCH + quote(wd) + "&page=%d" % n)
        items = [self._item(it) for it in ((data.get("data") or {}).get("result") or [])]
        return self.page(items, n, 20)

    # ================= 入口：详情 =================
    def detailContent(self, ids):
        result = []
        for vid in ids:
            aid = str(vid)
            data = self._get_json(self.VIEW + aid).get("data") or {}
            duration = int(data.get("duration") or 0)
            names, values = [], []
            for page in (data.get("pages") or []):
                part = str(page.get("part") or "").replace("$", "_").replace("#", "_")
                cid = str(page.get("cid") or "")
                names.append(part or ("P%d" % (len(names) + 1)))
                values.append("%s+ %s" % (aid, cid))
            result.append({
                "vod_id": aid,
                "vod_name": str(data.get("title") or ""),
                "vod_pic": str(data.get("pic") or ""),
                "type_name": str(data.get("tname") or ""),
                "vod_year": "", "vod_area": "", "vod_actor": "", "vod_director": "",
                "vod_remarks": ("%d分钟" % (duration // 60)) if duration else "",
                "vod_content": str(data.get("desc") or ""),
                "vod_play_from": "B站",
                "vod_play_url": "#".join("%s$%s" % (a, b) for a, b in zip(names, values)),
            })
        return {"list": result}

    # ================= 入口：播放 =================
    def playerContent(self, flag, id, vipFlags):
        parts = re.split(r"\+", str(id or ""))
        if len(parts) < 2:
            return {"parse": 0, "msg": "播放值缺少 cid"}
        url = (self.PLAYURL + parts[0].strip() + "&cid= " + parts[1].strip() + "&qn=120&fourk=1")
        data = self._get_json(url)
        durl = ((data.get("data") or {}).get("durl") or [])
        if not durl:
            return {"parse": 0, "msg": "未取到播放地址（可能需要登录 Cookie 或大会员）"}
        return {"url": str(durl[0].get("url") or ""), "parse": 0, "playUrl": "",
                "header": {"User-Agent": self.UA, "Referer": "https://www.bilibili.com"}}
