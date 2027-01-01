"""TVBox 站点源 — 看剧Me（yunqiapi.kanju.me）— CatVodSpider Python 爬虫（jar: spider.jar → KanJuMe）。"""
import time
import uuid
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





# ---- 纯 Python AES-128/192/256（Cha quopy 不带 cryptography，故自带实现）----

def _xtime(a):
    a <<= 1
    return (a ^ 0x11B) & 0xFF if a & 0x100 else a


def _build_tables():
    alog = [0] * 256
    log = [0] * 256
    x = 1
    for i in range(255):
        alog[i] = x
        log[x] = i
        x = _xtime(x) ^ x          # x *= 3
    return alog, log


_ALOG, _LOG = _build_tables()


def _mul(a, b):
    if a == 0 or b == 0:
        return 0
    return _ALOG[(_LOG[a] + _LOG[b]) % 255]


def _build_sbox():
    sbox = [0] * 256
    for i in range(256):
        inv = 0 if i == 0 else _ALOG[(255 - _LOG[i]) % 255]
        s = inv
        for _ in range(4):
            inv = ((inv << 1) | (inv >> 7)) & 0xFF
            s ^= inv
        sbox[i] = (s ^ 0x63) & 0xFF
    return sbox


_SBOX = _build_sbox()
_INV_SBOX = [0] * 256
for _i in range(256):
    _INV_SBOX[_SBOX[_i]] = _i

_RCON = [0x01]
for _i in range(1, 15):
    _v = _RCON[-1]
    _v = _xtime(_v)
    _RCON.append(_v)


def _expand_key(key):
    nk = len(key) // 4
    nr = nk + 6
    w = [list(key[4 * i:4 * i + 4]) for i in range(nk)]
    for i in range(nk, 4 * (nr + 1)):
        t = list(w[i - 1])
        if i % nk == 0:
            t = t[1:] + t[:1]
            t = [_SBOX[b] for b in t]
            t[0] ^= _RCON[i // nk - 1]
        elif nk > 6 and i % nk == 4:
            t = [_SBOX[b] for b in t]
        w.append([w[i - nk][j] ^ t[j] for j in range(4)])
    return w, nr


def _encrypt_block(block, w, nr):
    s = [[block[c * 4 + r] for c in range(4)] for r in range(4)]
    for c in range(4):
        for r in range(4):
            s[r][c] ^= w[c][r]
    for rnd in range(1, nr + 1):
        for r in range(4):
            for c in range(4):
                s[r][c] = _SBOX[s[r][c]]
        for r in range(1, 4):
            s[r] = s[r][r:] + s[r][:r]
        if rnd != nr:
            for c in range(4):
                a = [s[r][c] for r in range(4)]
                s[0][c] = _mul(a[0], 2) ^ _mul(a[1], 3) ^ a[2] ^ a[3]
                s[1][c] = a[0] ^ _mul(a[1], 2) ^ _mul(a[2], 3) ^ a[3]
                s[2][c] = a[0] ^ a[1] ^ _mul(a[2], 2) ^ _mul(a[3], 3)
                s[3][c] = _mul(a[0], 3) ^ a[1] ^ a[2] ^ _mul(a[3], 2)
        for c in range(4):
            for r in range(4):
                s[r][c] ^= w[rnd * 4 + c][r]
    return bytes(s[r][c] for c in range(4) for r in range(4))


def _decrypt_block(block, w, nr):
    s = [[block[c * 4 + r] for c in range(4)] for r in range(4)]
    for c in range(4):
        for r in range(4):
            s[r][c] ^= w[nr * 4 + c][r]
    for rnd in range(nr - 1, -1, -1):
        for r in range(1, 4):
            s[r] = s[r][-r:] + s[r][:-r]
        for r in range(4):
            for c in range(4):
                s[r][c] = _INV_SBOX[s[r][c]]
        for c in range(4):
            for r in range(4):
                s[r][c] ^= w[rnd * 4 + c][r]
        if rnd != 0:
            for c in range(4):
                a = [s[r][c] for r in range(4)]
                s[0][c] = _mul(a[0], 14) ^ _mul(a[1], 11) ^ _mul(a[2], 13) ^ _mul(a[3], 9)
                s[1][c] = _mul(a[0], 9) ^ _mul(a[1], 14) ^ _mul(a[2], 11) ^ _mul(a[3], 13)
                s[2][c] = _mul(a[0], 13) ^ _mul(a[1], 9) ^ _mul(a[2], 14) ^ _mul(a[3], 11)
                s[3][c] = _mul(a[0], 11) ^ _mul(a[1], 13) ^ _mul(a[2], 9) ^ _mul(a[3], 14)
    return bytes(s[r][c] for c in range(4) for r in range(4))


def aes_cbc_decrypt(data, key, iv):
    """AES/CBC/PKCS5Padding 解密（Java Cipher 同款）。"""
    if not data:
        return b""
    w, nr = _expand_key(key)
    out = bytearray()
    prev = iv
    for i in range(0, len(data) - len(data) % 16, 16):
        blk = _decrypt_block(data[i:i + 16], w, nr)
        out.extend(b ^ p for b, p in zip(blk, prev))
        prev = data[i:i + 16]
    out = bytes(out)
    if out:
        pad = out[-1]
        if 1 <= pad <= 16:
            out = out[:-pad]
    return out





def aes_cbc_encrypt(data, key, iv):
    """AES/CBC/PKCS5Padding 加密（KanJuMe 请求签名用）。"""
    w, nr = _expand_key(key)
    pad = 16 - len(data) % 16
    data = data + bytes([pad]) * pad
    out = bytearray()
    prev = iv
    for i in range(0, len(data), 16):
        blk = bytes(a ^ b for a, b in zip(data[i:i + 16], prev))
        enc = _encrypt_block(blk, w, nr)
        out.extend(enc)
        prev = enc
    return bytes(out)


class Spider(BaseSpider):
    """看剧Me（yunqiapi.kanju.me），来源 jar/spider.jar → com.github.catvod.spider.KanJuMe。

    接口与签名（2027-01-01 实测通过）：
      · 每个请求带 header：sign / version=3.6.6 / appId=d7123193b285 / uuid / timestamp(毫秒)
      · sign = iv(16 个 hex 字符) + base64(AES-256-CBC(JSON{version,appId,uuid,timestamp}, key, iv))
        key = "2hDMEjC1usrfKYrjge9cEaDBZKcUTVvj"，IV 即 sign 前 16 字符
      · 响应 {"status":200,"obj":"..."}；obj 长度 >= 16 时：前 16 字符是 IV，其余是 base64 密文
      · 接口：
          GET  /v1-0/category                       分类
          GET  /v1-0/vods/by-category?current=&size=15&category=
          GET  /v1-0/vods/detail/{vodId}            详情（playChannels[].serial[]）
          GET  /v1-0/vods/by-name?current=&size=15&name=
          POST /v2-0/vods/parse {code,seriousIndex,vodId} → {url,userAgent}
      · 播放 id 形如 "<code>|<vodId>|<集序号>"
    """

    API = "https://yunqiapi.kanju.me"
    KEY = b"2hDMEjC1usrfKYrjge9cEaDBZKcUTVvj"
    APP_ID = "d7123193b285"
    VERSION = "3.6.6"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36")

    def __init__(self):
        self.net = None
        self.uuid = ""

    def init(self, extend=""):
        self.uuid = str(uuid.uuid4())
        if self.net is not None and hasattr(self.net, "getUserAgent"):
            ua = self.net.getUserAgent()
            if ua:
                self.UA = str(ua)

    # ---------- 签名 ----------
    def _sign_headers(self):
        if not self.uuid:
            self.uuid = str(uuid.uuid4())
        iv = uuid.uuid4().hex[:16]
        ts = str(int(time.time() * 1000))
        payload = json.dumps({"version": self.VERSION, "appId": self.APP_ID,
                              "uuid": self.uuid, "timestamp": int(ts)},
                             separators=(",", ":"))
        sign = iv + base64.b64encode(
            aes_cbc_encrypt(payload.encode("utf-8"), self.KEY, iv.encode("utf-8"))).decode()
        return {"sign": sign, "version": self.VERSION, "appId": self.APP_ID,
                "uuid": self.uuid, "timestamp": ts,
                "User-Agent": self.UA, "Accept-Language": "zh-CN,zh;q=0.9"}

    @staticmethod
    def _decrypt_obj(obj):
        if not isinstance(obj, str) or len(obj) < 16:
            return obj
        try:
            iv = obj[:16].encode("utf-8")
            raw = aes_cbc_decrypt(base64.b64decode(obj[16:]), Spider.KEY, iv)
            return raw.decode("utf-8", "replace")
        except Exception:
            return obj

    def _request(self, url, payload=None):
        headers = self._sign_headers()
        if payload is None:
            opts = {"timeout": TIMEOUT, "headers": headers}
        else:
            headers["Content-Type"] = "application/json; charset=utf-8"
            opts = {"timeout": TIMEOUT, "headers": headers, "method": "POST",
                    "body": json.dumps(payload, separators=(",", ":"))}
        resp = self.net.req(url, opts)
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
        if int(root.get("status") or 0) != 200:
            raise RuntimeError("接口返回 status=%s msg=%s" % (root.get("status"), root.get("msg")))
        obj = self._decrypt_obj(root.get("obj"))
        try:
            return json.loads(obj) if isinstance(obj, str) else obj
        except Exception:
            return obj

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        data = self._request(self.API + "/v1-0/category")
        classes = []
        for it in (data or []):
            classes.append({"type_id": str(it.get("typeId")), "type_name": str(it.get("typeName") or "")})
        return {"class": classes}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        n = max(1, int(str(pg or 1)))
        url = "%s/v1-0/vods/by-category?current=%d&size=15&category=%s" % (self.API, n, quote(str(tid)))
        data = self._request(url) or {}
        items = []
        for it in (data.get("records") or []):
            items.append({"vod_id": str(it.get("vodId")), "vod_name": str(it.get("vodName") or ""),
                          "vod_pic": str(it.get("vodPic") or ""),
                          "vod_remarks": str(it.get("vodRemarks") or "")})
        pages = int(data.get("pages") or 1) or 1
        return {"list": items, "page": n, "pagecount": pages, "limit": 15}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        kw = str(key or "").strip()
        n = max(1, int(str(pg or 1)))
        if not kw:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0}
        url = "%s/v1-0/vods/by-name?current=%d&size=15&name=%s" % (self.API, n, quote(kw))
        data = self._request(url) or {}
        items = []
        for it in (data.get("records") or []):
            items.append({"vod_id": str(it.get("vodId")), "vod_name": str(it.get("vodName") or ""),
                          "vod_pic": str(it.get("vodPic") or ""),
                          "vod_remarks": str(it.get("vodRemarks") or "")})
        pages = int(data.get("pages") or 1) or 1
        return {"list": items, "page": n, "pagecount": pages, "limit": 15}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        result = []
        for vid in (ids or []):
            vid = str(vid or "").strip()
            if not vid:
                continue
            d = self._request("%s/v1-0/vods/detail/%s" % (self.API, quote(vid))) or {}
            froms, urls = [], []
            for ch in (d.get("playChannels") or []):
                serial = ch.get("serial") or []
                code = str(ch.get("code") or "")
                if not serial:
                    continue
                eps = []
                for i, name in enumerate(serial):
                    eps.append("%s$%s|%s|%d" % (str(name or ("第%d集" % (i + 1))), code, vid, i + 1))
                froms.append(str(ch.get("name") or "线路%d" % (len(froms) + 1)))
                urls.append("#".join(eps))
            pic = str(d.get("vodPicSlide") or d.get("vodPic") or "")
            vod = {
                "vod_id": vid,
                "vod_name": str(d.get("vodName") or ""),
                "vod_pic": pic,
                "vod_year": str(d.get("vodYear") or ""),
                "vod_area": str(d.get("vodArea") or ""),
                "vod_remarks": str(d.get("vodRemarks") or ""),
                "vod_actor": str(d.get("vodActor") or ""),
                "vod_director": str(d.get("vodDirector") or ""),
                "vod_content": str(d.get("vodContent") or ""),
                "vod_play_from": "$$$".join(froms),
                "vod_play_url": "$$$".join(urls),
            }
            if not vod["vod_play_from"]:
                vod["vod_remarks"] = (vod["vod_remarks"] + " 无播放源").strip()
            result.append(vod)
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        val = str(id or "")
        parts = val.split("|")
        if len(parts) < 3:
            return {"parse": 0, "msg": "播放 id 格式不正确: %s" % val}
        code, vod_id, idx = parts[0], parts[1], parts[2]
        try:
            index = int(idx)
        except Exception:
            index = 1
        data = self._request(self.API + "/v2-0/vods/parse",
                             {"code": code, "seriousIndex": index, "vodId": vod_id}) or {}
        url = str(data.get("url") or "")
        if not url:
            return {"parse": 0, "msg": "解析接口未返回播放地址"}
        ua = str(data.get("userAgent") or "") or self.UA
        return {"parse": 0, "url": url, "header": {"User-Agent": ua}}
