"""TVBox 站点源 — 梨园荟戏曲（fly.daoran.tv）— CatVodSpider Python 爬虫（jar: spider.jar → AppLY）。"""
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
    """梨园荟/戏曲（fly.daoran.tv），来源 jar/spider.jar → com.github.catvod.spider.AppLY。

    接口（2027-01-01 实测通过，全部为 POST JSON）：
      · 公共头：Content-Type: application/json;charset=utf-8、User-Agent: okhttp/3.9.1、
        md5: SkvyrWqK9QHTdCT12Rhxunjx+WwMTe9y4KwgeASFDhbYabRSPskR0Q==（jar 内写死的固定值，不是动态签名）
      · 首页分类 /API_ROP/page/setinf/get  body {leastNum,memberId,project,userId} → sects[{code,name}]
      · 分类列表 /API_ROP/search/album/list body {cur,free,item:"o5",pageSize,sect:[code]} → pb{totalPage,pageSize,totalCount,dataList[]{code,name,img,publishTime}}
      · 详情     /API_ROP/album/res/list    body {albumCode,cur:"1",project,pageSize:2147483647,selectFlag:"0",userId} → album{name,sect,des,artistName,publishTime,img} + pb.dataList[]{code,name}
      · 播放     /API_ROP/play/get/playurl  body {item:"y9",nodeCode:"001000",project,px:"2",resCode,userId(固定 hex)} → playres.playurl（m3u8）
    封面前缀：https://ottphoto.daoran.tv/HD/
    """

    API = "https://fly.daoran.tv"
    PIC = "https://ottphoto.daoran.tv/HD/"
    PROJECT = "lyhxcx"
    USER = "yszyz"
    PLAY_USER = "92315ec6e58a45ba7f47fd143b3d7956"
    MD5 = "SkvyrWqK9QHTdCT12Rhxunjx+WwMTe9y4KwgeASFDhbYabRSPskR0Q=="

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
        return {"Content-Type": "application/json;charset=utf-8",
                "User-Agent": "okhttp/3.9.1",
                "md5": self.MD5}

    def _post(self, path, payload):
        url = self.API + path
        resp = self.net.req(url, {"timeout": TIMEOUT, "headers": dict(self.headers),
                                  "method": "POST",
                                  "body": json.dumps(payload, ensure_ascii=False)})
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
        if int(root.get("code") or 0) != 10000000:
            raise RuntimeError("接口返回 code=%s text=%s" % (root.get("code"), root.get("text")))
        return root

    @staticmethod
    def _items(data_list):
        out = []
        for it in (data_list or []):
            img = str(it.get("img") or "")
            out.append({"vod_id": str(it.get("code") or ""),
                        "vod_name": str(it.get("name") or ""),
                        "vod_pic": (Spider.PIC + img) if img else "",
                        "vod_remarks": str(it.get("publishTime") or "")})
        return out

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        root = self._post("/API_ROP/page/setinf/get",
                          {"leastNum": "0", "memberId": self.USER,
                           "project": self.PROJECT, "userId": self.USER})
        classes = [{"type_id": str(s.get("code") or ""), "type_name": str(s.get("name") or "")}
                   for s in (root.get("sects") or []) if s.get("code")]
        return {"class": classes}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        n = max(1, int(str(pg or 1)))
        root = self._post("/API_ROP/search/album/list",
                          {"cur": str(n), "free": "0", "item": "o5", "pageSize": "20",
                           "sect": [str(tid)]})
        pb = root.get("pb") or {}
        items = self._items(pb.get("dataList"))
        return {"list": items, "page": n,
                "pagecount": int(pb.get("totalPage") or 1) or 1,
                "limit": int(pb.get("pageSize") or 20) or 20}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        # jar 里 AppLY.searchContent 直接 super（无实现），站点也没有搜索页
        return {"list": [], "page": 1, "pagecount": 1, "limit": 0}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        result = []
        for vid in (ids or []):
            vid = str(vid or "").strip()
            if not vid:
                continue
            root = self._post("/API_ROP/album/res/list",
                              {"albumCode": vid, "cur": "1", "project": self.PROJECT,
                               "pageSize": "2147483647", "selectFlag": "0", "userId": self.USER})
            alb = root.get("album") or {}
            eps = []
            for i, it in enumerate(((root.get("pb") or {}).get("dataList") or [])):
                name = str(it.get("name") or ("第%d集" % (i + 1)))
                eps.append("%s$%s" % (name, str(it.get("code") or "")))
            img = str(alb.get("img") or "")
            vod = {
                "vod_id": vid,
                "vod_name": str(alb.get("name") or ""),
                "vod_pic": (self.PIC + img) if img else DEFAULT_PIC,
                "vod_year": str(alb.get("publishTime") or ""),
                "vod_area": "",
                "vod_actor": str(alb.get("artistName") or ""),
                "vod_director": str(alb.get("vod_director") or ""),
                "vod_content": str(alb.get("des") or ""),
                "type_name": str(alb.get("sect") or ""),
                "vod_play_from": "在线播放" if eps else "",
                "vod_play_url": "#".join(eps),
            }
            if not eps:
                vod["vod_remarks"] = "无播放源"
            result.append(vod)
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        res_code = str(id or "").strip()
        if not res_code:
            return {"parse": 0, "msg": "播放 id 为空"}
        try:
            root = self._post("/API_ROP/play/get/playurl",
                              {"item": "y9", "nodeCode": "001000", "project": self.PROJECT,
                               "px": "2", "resCode": res_code, "userId": self.PLAY_USER})
        except Exception as exc:
            return {"parse": 0, "msg": "解析失败: %s" % exc}
        url = str((root.get("playres") or {}).get("playurl") or "").strip()
        if not url:
            return {"parse": 0, "msg": "解析接口未返回播放地址"}
        return {"parse": 0, "url": url, "header": {"User-Agent": "okhttp/3.9.1"}}
