"""TVBox 爬虫公共片段（每个爬虫文件自带一份，CatVodSpider 不允许本地 import）。"""
import base64
import json
import random
import re
import time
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
    """独播库（duboku），来源 jar/spider.jar → com.github.catvod.spider.Duboku。

    站点已改成 JSON API（api.dbokutv.com），请求需带动态签名：
      · sign   = 以 (now+60) 为种子的伪随机串（字符集 0-9a-zA-Z）
      · ssid   = base64( 时间戳串 与 毫秒串 交错 )，并把 '=' 换成 '.'
      · token  = 以 (now+38) 为种子的伪随机串（字符集 XYZ0-9a-z...）
    返回值里的 DId/TnId/VId/HId 等 id 都是“每 10 字符反转 + '.' 还原 '=' 再 base64”的编码。
    """

    API = "https://api.dbokutv.com"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36")
    CLASSES = [("1", "电影"), ("2", "电视剧"), ("3", "综艺"), ("4", "动漫"),
               ("21", "短剧"), ("20", "港剧"), ("13", "陆剧"), ("15", "日韩剧"),
               ("14", "台泰剧")]

    def __init__(self):
        self.net = None

    def init(self, extend=None):
        pass

    @property
    def headers(self):
        # 实测带 Referer 会被 WAF 回 417，故只保留 UA
        return {"User-Agent": self.UA}

    # ---------- 签名 ----------
    @staticmethod
    def _rand_word(n, seed, alphabet):
        rnd = random.Random(seed)
        return "".join(alphabet[rnd.randrange(len(alphabet))] for _ in range(n))

    def _query(self):
        now = int(time.time())
        rnd = random.Random(now)
        nxt = rnd.randrange(800000000) % 800000001
        ms = str(int(time.time() * 1000))
        a = str(100000000 + nxt)
        b = str(900000000 - nxt)
        merged = []
        m = min(len(a), len(ms))
        for i in range(m):
            merged.append(a[i]); merged.append(ms[i])
        merged.append(a[m:]); merged.append(ms[m:])
        ssid = base64.b64encode("".join(merged).encode()).decode().replace("=", ".")
        sign = self._rand_word(60, 60 + now,
                               "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")
        token = self._rand_word(38, now + 38,
                                "XYZ0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVW")
        return "?sign=%s&ssid=%s&token=%s" % (sign, ssid, token)

    @staticmethod
    def _decode(s):
        """每 10 字符反转，再把 '.' 换回 '=' 后 base64 解码。"""
        s = str(s or "")
        out = "".join(s[i:i + 10][::-1] for i in range(0, len(s), 10))
        out = out.replace(".", "=")
        pad = (-len(out)) % 4
        out += "=" * pad
        try:
            return base64.b64decode(out).decode("utf-8", "replace")
        except Exception:
            return ""

    # ---------- 底层 ----------
    def _get_json(self, url):
        r = self.net.req(url, {"timeout": TIMEOUT, "headers": dict(self.headers)})
        if r.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (r.get("error"), url))
        code = r.get("code") or 0
        c = r.get("content")
        if isinstance(c, (bytes, bytearray)):
            c = bytes(c).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        try:
            return json.loads(c or "[]")
        except Exception:
            raise RuntimeError("JSON 解析失败: %s" % url)

    def _api(self, path):
        return self._get_json(self.API + path + self._query())

    # ---------- 条目 ----------
    def _item(self, it):
        name = it.get("Name") or ""
        did = self._decode(it.get("DId"))
        pic = self._decode(it.get("TnId"))
        remark = ""
        if it.get("Tag"):
            remark = str(it.get("Tag"))
        elif it.get("Rating"):
            remark = "%s分" % it.get("Rating")
        return {"vod_id": did, "vod_name": name, "vod_pic": pic, "vod_remarks": remark}

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        classes = [{"type_id": t, "type_name": n} for t, n in self.CLASSES]
        data = self._api("/home")
        items = []
        for sec in data or []:
            if not isinstance(sec, dict):
                continue
            for it in (sec.get("VodList") or []):
                if isinstance(it, dict):
                    items.append(self._item(it))
        return {"class": classes, "list": items}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        ext = extend or {}
        tid = ext.get("cateId") or tid
        area = ext.get("area") or ""
        year = ext.get("year") or ""
        by = ext.get("by") or ""
        cls = ext.get("class") or ""
        lang = ext.get("lang") or ""
        path = "/vodshow/%s-%s-%s-%s-%s-%s-%s---%s---.html" % (
            tid, area, by, cls, lang, "", "", pg)
        data = self._api(path)
        items = []
        if isinstance(data, dict):
            for it in (data.get("VodList") or []):
                if isinstance(it, dict):
                    items.append(self._item(it))
        try:
            num = int(str(pg))
        except Exception:
            num = 1
        return {"list": items, "page": num, "pagecount": num + 1,
                "limit": 48, "total": len(items)}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        result = []
        for vid in ids:
            vid = str(vid)
            data = self._api(vid)
            if not isinstance(data, dict):
                continue
            eps = []
            for it in (data.get("Playlist") or []):
                if not isinstance(it, dict):
                    continue
                eps.append("%s$%s" % (it.get("EpisodeName") or "播放",
                                      self._decode(it.get("VId"))))
            actors = data.get("Actor") or []
            if isinstance(actors, list):
                actors = ",".join(str(x) for x in actors)
            result.append({
                "vod_id": vid,
                "vod_name": data.get("Name") or "",
                "vod_pic": self._decode(data.get("TnId")),
                "vod_year": data.get("ReleaseYear") or "",
                "vod_area": data.get("Region") or "",
                "vod_actor": actors,
                "vod_director": data.get("Director") or "",
                "vod_content": data.get("Description") or "",
                "type_name": data.get("Genre") or "",
                "vod_play_from": "独播库" if eps else "",
                "vod_play_url": "#".join(eps),
            })
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        url = str(id or "")
        if "$" in url:
            url = url.split("$", 1)[-1]
        try:
            data = self._api(url)
            play = self._decode(data.get("HId")) if isinstance(data, dict) else ""
        except Exception:
            play = ""
        return {"parse": 0, "url": play, "header": json.dumps({
            "User-Agent": self.UA,
            "origin": "https://w.duboku.io",
            "referer": "https://w.duboku.io/",
        }), "jx": "", "playUrl": ""}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        data = self._api("/vodsearch&wd=" + quote(str(key or "")))
        items = []
        if isinstance(data, list):
            for it in data:
                if isinstance(it, dict):
                    items.append(self._item(it))
        return {"list": items, "page": 1, "pagecount": 1, "limit": len(items) or 20,
                "total": len(items)}
