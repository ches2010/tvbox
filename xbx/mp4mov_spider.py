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


def aes_ecb_encrypt(data, key):
    """AES/ECB/PKCS5Padding 加密（Mp4Mov 搜索签名用）。"""
    w, nr = _expand_key(key)
    pad = 16 - len(data) % 16
    data = data + bytes([pad]) * pad
    out = bytearray()
    for i in range(0, len(data), 16):
        out.extend(_encrypt_block(data[i:i + 16], w, nr))
    return bytes(out)

import base64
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
    """MP4电影（Mp4Mov）— mp4us.com，磁力/ed2k 下载站。

    来源：jar/XYQ.jar → com.github.catvod.spider.Mp4Mov（反编译完整）。
    站点根默认 https://www.mp4us.com，config 的 ext 非空时覆盖（Java: init → f104 = str）。
    请求头：固定 Chrome/94 UA + Referer = 站点根。

    - homeContent：固定分类「电视剧&最新电影&动作片&科幻片&爱情片&喜剧片&恐怖片&战争片&
      剧情片&纪录片&动画片」对应 id「10&99&1&2&3&4&5&6&7&8&9」，filter 为真时回空 filters；
    - categoryContent：站点 + /list/<tid>-<pg>.html；tid=99（电视剧）走 `div#list_dy ul>li`
      （标题取 a 文字、无封面、副标题 .time），其它走 `div#list_all ul>li`
      （标题 h2、封面 img@data-original、副标题 .update_time）；标题含「《…》」时从「《」截断；
    - searchContent：POST 站点 + /search/，字段 wd、p、t；
      t = AES/ECB/PKCS5Padding(秒级时间戳, key="7890789078907890") 的 Base64（Java 用 NO_PADDING）；
    - detailContent：封面 `div.pic>img@src`、标题 `div.article-header>h1`、
      类型取 `ul.breadcrumb li` 第 2 项；线路 = 多个 `ul.down-list`，
      每线路取 `li:has(a[href^=ed2k],a[href^=magnet])`，集名 = a@title、播放值 = a@href；
      类型含「电视剧」时该线路倒序；线路名「列表1/列表2…」，线路间 `$$$`；
    - playerContent：原样把磁力/ed2k 交 App（parse=0）。
    """

    SITE_DEFAULT = "https://www.mp4us.com"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/94.0.4606.54 Safari/537.36")
    SIGN_KEY = b"7890789078907890"
    CLASS_NAMES = "电视剧&最新电影&动作片&科幻片&爱情片&喜剧片&恐怖片&战争片&剧情片&纪录片&动画片".split("&")
    CLASS_IDS = "10&99&1&2&3&4&5&6&7&8&9".split("&")
    MAX_PAGE = 2147483647

    def __init__(self):
        self.net = None
        self.site = self.SITE_DEFAULT

    def init(self, extend=""):
        ext = str(extend or "").strip()
        if ext:
            self.site = ext.rstrip("/")

    def _headers(self):
        return {"User-Agent": self.UA, "Referer": self.site + "/"}

    def _get(self, url):
        resp = self.net.req(url, {"timeout": TIMEOUT, "headers": self._headers()})
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp["error"], url))
        if (resp.get("code") or 0) >= 400:
            raise RuntimeError("HTTP %s: %s" % (resp.get("code"), url))
        return resp.get("content") or ""

    def _sign(self):
        ts = str(int(time.time()))
        enc = aes_ecb_encrypt(ts.encode("utf-8"), self.SIGN_KEY)
        return base64.b64encode(enc).decode("ascii").rstrip("=")   # Java Base64 flag=2（NO_PADDING）

    @staticmethod
    def _title(block):
        t = _text(block)
        if "《" in t and "》" in t:
            t = t[t.index("《"):]
        return t

    def homeContent(self, filter):
        classes = [{"type_id": self.CLASS_IDS[i], "type_name": n}
                   for i, n in enumerate(self.CLASS_NAMES)]
        result = {"class": classes}
        if filter:
            result["filters"] = {}
        return result

    def categoryContent(self, tid, pg, filter, extend):
        n = int(str(pg or 1))
        url = "%s/list/%s-%d.html" % (self.site, tid, n)
        html = self._get(url)
        is_tv = str(tid) == "99"
        sel = "div#list_dy ul>li" if is_tv else "div#list_all ul>li"
        items = []
        for li in _select(html, sel):
            links = _select(li, "a")
            if not links:
                continue
            href = _attr(links[0], "href")
            if not href:
                continue
            if is_tv:
                name = self._title(_text(links[0]))
                pic, sub = "", _select(li, ".time")
            else:
                h2 = _select(li, "h2")
                name = self._title(_text(h2[0])) if h2 else self._title(_text(links[0]))
                img = _select(li, "img")
                pic = _attr(img[0], "data-original") if img else ""
                sub = _select(li, ".update_time")
            vid = href if href.startswith("http") else self.site + href
            items.append({"vod_id": vid, "vod_name": name, "vod_pic": pic,
                          "vod_remarks": "", "vod_content": _text(sub[0]) if sub else ""})
        return {"list": items, "page": n, "pagecount": self.MAX_PAGE,
                "limit": len(items), "total": self.MAX_PAGE}

    def searchContent(self, key, quick, pg="1"):
        wd = str(key or "").strip()
        n = int(str(pg or 1))
        if not wd:
            return {"list": [], "page": n, "pagecount": 1, "limit": 0}
        body = "&".join(["wd=%s" % quote(wd), "p=%d" % n, "t=%s" % quote(self._sign())])
        headers = self._headers()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        resp = self.net.req(self.site + "/search/", {"timeout": TIMEOUT, "headers": headers,
                                                     "method": "POST", "body": body})
        if resp.get("error"):
            raise RuntimeError("请求失败: %s" % resp["error"])
        if (resp.get("code") or 0) >= 400:
            raise RuntimeError("HTTP %s" % resp.get("code"))
        html = resp.get("content") or ""
        items = []
        for li in _select(html, "div#list_all ul>li"):
            links = _select(li, "a")
            if not links:
                continue
            href = _attr(links[0], "href")
            if not href:
                continue
            h2 = _select(li, "h2")
            name = self._title(_text(h2[0])) if h2 else self._title(_text(links[0]))
            img = _select(li, "img")
            pic = _attr(img[0], "data-original") if img else ""
            sub = _select(li, ".update_time")
            vid = href if href.startswith("http") else self.site + href
            items.append({"vod_id": vid, "vod_name": name, "vod_pic": pic,
                          "vod_remarks": "", "vod_content": _text(sub[0]) if sub else ""})
        return self.page(items, n, 20)

    def detailContent(self, ids):
        result = []
        for vid in ids:
            url = vid if str(vid).startswith("http") else self.site + str(vid)
            html = self._get(url)
            pics = _select(html, "div.pic>img")
            pic = _attr(pics[0], "src") if pics else ""
            titles = _select(html, "div.article-header>h1")
            name = _text(titles[0]) if titles else ""
            crumbs = _select(html, "ul.breadcrumb li")
            type_name = _text(crumbs[1]) if len(crumbs) > 1 else ""
            froms, urls = [], []
            for i, box in enumerate(_select(html, "ul.down-list")):
                eps = _select(box, "li:has(a[href^=ed2k],a[href^=magnet])")
                if "电视剧" in type_name:
                    eps = list(reversed(eps))
                names, values = [], []
                for li in eps:
                    a_list = _select(li, "a")
                    if not a_list:
                        continue
                    title = _attr(a_list[0], "title") or _text(a_list[0])
                    href = _attr(a_list[0], "href")
                    if not href:
                        continue
                    names.append(re.sub(r"[$#]", "", title) or ("第%d集" % (len(names) + 1)))
                    values.append(href)
                if values:
                    froms.append("列表%d" % (i + 1))
                    urls.append("#".join("%s$%s" % (a, b) for a, b in zip(names, values)))
            result.append({"vod_id": url, "vod_name": name, "vod_pic": pic,
                           "type_name": type_name, "vod_remarks": "", "vod_content": "",
                           "vod_play_from": "$$$".join(froms),
                           "vod_play_url": "$$$".join(urls)})
        return {"list": result}

    def playerContent(self, flag, id, vipFlags):
        return {"url": str(id or ""), "parse": 0, "playUrl": ""}
