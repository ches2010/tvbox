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
    """蜻蜓FM（qtfm.cn），来源 jar/spider.jar → com.github.catvod.spider.QingtingFM。"""

    BASE = "https://www.qtfm.cn"
    GQL = "https://webbff.qtfm.cn/www"
    API = "https://webapi.qtfm.cn/api/pc/radio/"
    LIVE = "https://lhttp-hw.qtfm.cn/live/"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36")
    IDS = ["217", "99", "3", "5", "7", "83", "19", "31", "44", "59", "69", "85",
           "111", "129", "139", "151", "169", "187", "202", "239", "254", "257",
           "259", "281", "291", "316", "327", "351", "357", "308", "342", "433",
           "442", "429", "439", "432", "441", "430", "431", "440", "438", "435",
           "436", "434"]
    NAMES = ["广东", "浙江", "北京", "天津", "河北", "上海", "山西", "内蒙古", "辽宁",
             "吉林", "黑龙江", "江苏", "安徽", "福建", "江西", "山东", "河南", "湖北",
             "湖南", "广西", "海南", "重庆", "四川", "贵州", "云南", "陕西", "甘肃",
             "宁夏", "新疆", "西藏", "青海", "资讯", "音乐", "交通", "经济", "文艺",
             "都市", "体育", "双语", "综合", "生活", "旅游", "曲艺", "方言"]

    def __init__(self):
        self.net = None

    def init(self, extend=None):
        pass

    @property
    def headers(self):
        return {"User-Agent": self.UA, "Referer": self.BASE}

    # ---------- 底层 ----------
    def _get(self, url):
        r = self.net.req(url, {"timeout": TIMEOUT, "headers": self.headers})
        if r.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (r.get("error"), url))
        code = r.get("code") or 0
        c = r.get("content")
        if isinstance(c, (bytes, bytearray)):
            c = bytes(c).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return c or ""

    def _gql(self, query):
        h = dict(self.headers)
        h["Content-Type"] = "application/json"
        body = json.dumps({"query": query}, ensure_ascii=False)
        r = self.net.req(self.GQL, {"timeout": TIMEOUT, "headers": h,
                                    "method": "POST", "body": body})
        if r.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (r.get("error"), self.GQL))
        code = r.get("code") or 0
        c = r.get("content")
        if isinstance(c, (bytes, bytearray)):
            c = bytes(c).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, self.GQL))
        try:
            return json.loads(c or "{}")
        except Exception:
            raise RuntimeError("JSON 解析失败: %s" % self.GQL)

    def _radio_items(self, arr):
        out = []
        for it in arr or []:
            if not isinstance(it, dict):
                continue
            pic = it.get("imgUrl") or ""
            if pic and "https" not in pic:
                pic = "https:" + pic
            out.append({"vod_id": str(it.get("id") or ""),
                        "vod_name": it.get("title") or "",
                        "vod_pic": pic,
                        "vod_remarks": it.get("desc") or ""})
        return out

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        classes = [{"type_id": i, "type_name": n} for i, n in zip(self.IDS, self.NAMES)]
        return {"class": classes, "filters": {}}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        ext = extend or {}
        cid = ext.get("cateId") or tid
        try:
            num = int(str(pg))
        except Exception:
            num = 1
        query = ("{\n    radioPage(cid:%s, page:%d){\n      contents\n    }\n  }"
                 % (str(cid), num))
        data = self._gql(query)
        try:
            items = (data["data"]["radioPage"]["contents"]["items"] or [])
        except Exception:
            items = []
        out = self._radio_items(items)
        return {"list": out, "page": num,
                "pagecount": num if len(out) < 12 else num + 1,
                "limit": 12, "total": 0}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        result = []
        for vid in ids:
            vid = str(vid)
            text = self._get(self.API + vid)
            try:
                album = json.loads(text).get("album") or {}
            except Exception:
                raise RuntimeError("详情 JSON 解析失败: %s" % vid)
            eps = ""
            if album.get("title") and album.get("id"):
                eps = "%s$%s" % (album.get("title"), album.get("id"))
            result.append({
                "vod_id": vid,
                "vod_name": album.get("title") or "",
                "vod_pic": album.get("cover") or "",
                "vod_content": album.get("description") or "",
                "vod_play_from": "蜻蜓FM" if eps else "",
                "vod_play_url": eps,
            })
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        url = "%s%s/64k.mp3" % (self.LIVE, str(id or "").strip("/"))
        return {"parse": 0, "url": url, "header": json.dumps(self.headers),
                "jx": "", "playUrl": ""}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        num = int(str(pg)) if str(pg).isdigit() else 1
        query = ('{\n        searchResultsPage(keyword:"%s", page:%d, '
                 'include:"channel_live" ) {\n          tdk,\n          searchData,\n'
                 '          numFound\n        }\n      }' % (str(key or ""), num))
        data = self._gql(query)
        try:
            arr = (data["data"]["searchResultsPage"]["searchData"] or [])
        except Exception:
            arr = []
        out = []
        for it in arr:
            if not isinstance(it, dict):
                continue
            out.append({"vod_id": str(it.get("id") or ""),
                        "vod_name": it.get("title") or "",
                        "vod_pic": it.get("cover") or "",
                        "vod_remarks": it.get("description") or ""})
        return {"list": out, "page": num, "pagecount": num, "limit": len(out) or 20,
                "total": len(out)}
