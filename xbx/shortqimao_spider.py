"""TVBox 站点源 — 七猫短剧（qmplaylet）— CatVodSpider Python 爬虫（jar: spider.jar → ShortQimao）。"""
import hashlib
import time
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
    """七猫短剧（qmplaylet），来源 jar/spider.jar → com.github.catvod.spider.ShortQimao。

    鉴权（2027-01-01 实测通过）：
      · 先取域名：GET https://neptune.qmplaylet.com/playlet-domain-android.json（UA okhttp/4.10.0）
        → data.bc = store 域名、data.ks = read 域名（缺省回落 api-store / api-read）
      · 每次请求带固定设备 JSON（uuid/device-id/AUTHORIZATION 等）→ base64 → 按字符集替换：
        '+'→'P'、'/'→'X'、数字→"MUlErYWbdJ"[i]、大写→"9saI0oy_HGitgNA8Fk3hfRqC4p"[i]、
        小写→"mBOuc6Kx5T-2zSZ1VvjQ7DwnLe"[i]，得到 qm-params
      · 业务参数按 key 排序拼 "k=v" + 盐 "d3dGiJc651gSQ8w1" 取 md5 作为 sign 参数
      · 请求头 sign = md5("AUTHORIZATION=app-version=10001application-id=com.duoduo.read"
        "channel=va-vivo_lfis-white=net-env=1platform=androidqm-params=<qm>reg=" + 盐)
      · 接口：store /api/v1/playlet/index（首页 tag_items / 分类 list）、store /api/v1/playlet/search（搜索）、
        read /player/api/v1/playlet/info（详情，play_list[].video_url 直接是 m3u8）
    """

    SALT = "d3dGiJc651gSQ8w1"
    DIG = "MUlErYWbdJ"
    UPP = "9saI0oy_HGitgNA8Fk3hfRqC4p"
    LOW = "mBOuc6Kx5T-2zSZ1VvjQ7DwnLe"
    AUTH = "6bcc46919d10d06a"
    DOMAIN_URL = "https://neptune.qmplaylet.com/playlet-domain-android.json"

    def __init__(self):
        self.net = None
        self.store = "https://api-store.qmplaylet.com"
        self.read = "https://api-read.qmplaylet.com"
        self.loaded = False

    def init(self, extend=""):
        self.loaded = False
        try:
            raw = self._http(self.DOMAIN_URL, {"User-Agent": "okhttp/4.10.0"})
            data = (json.loads(raw or "{}") or {}).get("data") or {}
            bc = str(data.get("bc") or "").rstrip("/")
            ks = str(data.get("ks") or "").rstrip("/")
            if bc.startswith("http"):
                self.store = bc
            if ks.startswith("http"):
                self.read = ks
        except Exception:
            pass
        self.loaded = True

    # ---------- 底层 ----------
    def _http(self, url, headers):
        resp = self.net.req(url, {"timeout": TIMEOUT, "headers": dict(headers)})
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp.get("error"), url))
        code = resp.get("code") or 0
        content = resp.get("content")
        if isinstance(content, (bytes, bytearray)):
            content = bytes(content).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return content or ""

    @staticmethod
    def _md5(text):
        return hashlib.md5(text.encode("utf-8")).hexdigest()

    def _qm_params(self):
        device = {
            "static_score": "0.8",
            "uuid": "00000000-6f7c-e347-0000-000000000000",
            "device-id": "202504012213236fa2ed536aed584e0cc8a6a09fe2f2d4016cdc5bc74f2d5f",
            "mac": "",
            "sourceuid": "9494817a02a93435",
            "refresh-type": "0",
            "model": "M2012K10C",
            "wlb-imei": "",
            "AUTHORIZATION": self.AUTH,
            "brand": "Redmi",
            "oaid": "",
            "oaid-no-cache": "",
            "sys-ver": "11",
            "trusted-id": "",
            "phone-level": "H",
            "imei": "",
            "wlb-uid": self.AUTH,
            "session-id": str(int(time.time() * 1000)),
        }
        raw = base64.b64encode(json.dumps(device, separators=(",", ":"), ensure_ascii=False).encode()).decode()
        out = []
        for ch in raw:
            if ch == "+":
                out.append("P")
            elif ch == "/":
                out.append("X")
            elif "0" <= ch <= "9":
                out.append(self.DIG[ord(ch) - 48])
            elif "A" <= ch <= "Z":
                out.append(self.UPP[ord(ch) - 65])
            elif "a" <= ch <= "z":
                out.append(self.LOW[ord(ch) - 97])
            else:
                out.append(ch)
        return "".join(out)

    def _call(self, base, path, params):
        qm = self._qm_params()
        payload = {k: ("" if v is None else v) for k, v in dict(params).items()}
        joined = "".join("%s=%s" % (k, payload[k]) for k in sorted(payload))
        payload["sign"] = self._md5(joined + self.SALT)
        query = "&".join("%s=%s" % (k, quote(str(v), safe="")) for k, v in payload.items())
        headers = {
            "authorization": "",
            "reg": "",
            "is-white": "",
            "user-agent": "webviewversion/0",
            "net-env": "1",
            "channel": "va-vivo_lf",
            "platform": "android",
            "application-id": "com.duoduo.read",
            "app-version": "10001",
            "qm-params": qm,
            "no-permiss": "3",
            "sign": self._md5(
                "AUTHORIZATION=app-version=10001application-id=com.duoduo.readchannel=va-vivo_lf"
                "is-white=net-env=1platform=androidqm-params=%sreg=" % qm + self.SALT),
        }
        text = self._http(base.rstrip("/") + path + "?" + query, headers)
        try:
            return json.loads(text or "{}")
        except Exception:
            raise RuntimeError("响应不是 JSON: %s%s" % (base, path))

    # ---------- 解析 ----------
    @staticmethod
    def _cards(rows):
        out = []
        for it in (rows or []):
            if not isinstance(it, dict):
                continue
            vid = str(it.get("playlet_id") or it.get("id") or "")
            if not vid:
                continue
            title = re.sub(r"<[^>]+>", "", str(it.get("title") or "")).strip()
            pic = ""
            for key in ("image_link", "image", "cover", "vertical_cover", "playlet_cover"):
                val = str(it.get(key) or "")
                if val:
                    pic = val
                    break
            remark = str(it.get("total_episode_num") or it.get("total_num") or it.get("sub_title") or "")
            out.append({"vod_id": vid, "vod_name": title, "vod_pic": pic, "vod_remarks": remark})
        return out

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        root = self._call(self.store, "/api/v1/playlet/index",
                          {"tag_id": "0", "playlet_privacy": "1", "operation": "1"})
        data = root.get("data") or {}
        classes = []
        for it in (data.get("tag_items") or []):
            tid = str(it.get("tag_id") or "")
            if tid:
                classes.append({"type_id": tid, "type_name": str(it.get("tag_name") or "")})
        return {"class": classes}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        n = max(1, int(str(pg or 1)))
        root = self._call(self.store, "/api/v1/playlet/index",
                          {"tag_id": str(tid), "next_id": str(n),
                           "playlet_privacy": "0" if str(tid) == "0" else "1"})
        data = root.get("data") or {}
        items = self._cards(data.get("list"))
        # 该接口用 next_id 游标翻页，站点不返回总页数；沿用 jar 的做法：有数据就允许继续翻
        return {"list": items, "page": n, "pagecount": n if not items else n + 1,
                "limit": len(items) or 20}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        kw = str(key or "").strip()
        if not kw:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0}
        root = self._call(self.store, "/api/v1/playlet/search",
                          {"extend": "", "page": "1", "wd": kw, "read_preference": "0",
                           "0": self.AUTH + str(int(time.time() * 1000))})
        data = root.get("data") or {}
        items = self._cards(data.get("list"))
        return {"list": items, "page": 1, "pagecount": 1, "limit": len(items) or 20}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        result = []
        for vid in (ids or []):
            vid = str(vid or "").strip()
            if not vid:
                continue
            root = self._call(self.read, "/player/api/v1/playlet/info", {"playlet_id": vid})
            data = root.get("data") or {}
            if not data:
                result.append({"vod_id": vid, "vod_name": vid, "vod_pic": DEFAULT_PIC,
                               "vod_play_from": "", "vod_play_url": "", "vod_remarks": "无详情"})
                continue
            pic = ""
            for key in ("image_link", "image", "cover"):
                val = str(data.get(key) or "")
                if val:
                    pic = val
                    break
            eps = []
            for i, ep in enumerate(data.get("play_list") or []):
                if not isinstance(ep, dict):
                    continue
                url = str(ep.get("video_url") or "")
                if not url:
                    continue
                sort = str(ep.get("sort") or (i + 1))
                eps.append("第%s集$%s" % (sort, url))
            vod = {
                "vod_id": vid,
                "vod_name": str(data.get("title") or vid),
                "vod_pic": pic or DEFAULT_PIC,
                "vod_year": "",
                "vod_area": "",
                "vod_actor": "",
                "vod_director": "",
                "vod_content": str(data.get("intro") or ""),
                "type_name": "",
                "vod_remarks": ("全%d集" % len(eps)) if eps else "无播放源",
                "vod_play_from": "七猫" if eps else "",
                "vod_play_url": "#".join(eps),
            }
            result.append(vod)
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        url = str(id or "").strip()
        if not url:
            return {"parse": 0, "msg": "播放 id 为空"}
        return {"parse": 0, "url": url,
                "header": {"User-Agent": "webviewversion/0",
                           "Referer": "Dalvik/2.1.0 (Linux; U; Android 11; M2012K10C Build/RP1.0.2011)"}}
