"""TVBox 站点源 — 酷我音乐（kuwo.cn，歌手维度）— CatVodSpider Python 爬虫（jar: spider.jar → Kuwo）。"""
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
    """酷我音乐（kuwo.cn），来源 jar/spider.jar → com.github.catvod.spider.Kuwo。

    玩法：以「歌手」为条目（vod_id = artistid），详情页把该歌手前 300 首歌做成剧集列表。
      · 分类   http://wapi.kuwo.cn/api/www/artist/artistInfo?category=&prefix=&pn=&rn=30 → data.artistList[]
      · 歌手   http://wapi.kuwo.cn/api/www/artist/artist?artistid= → data{name,pic300,pic,info}
      · 歌曲   http://wapi.kuwo.cn/api/www/artist/artistMusic?artistid=&pn=&rn=30 → data.list[]（最多取 10 页 / 300 首）
      · 播放   https://nmobi.kuwo.cn/mobi.s?…type=convert_url_with_sign&rid=&bitrate=128&format=mp3 → data.url
      · 搜索   https://search.kuwo.cn/r.s?…ft=artist&rformat=json → abslist[]（歌手）
    注意：wapi 有频率限制（连续请求会 429），详情里页与页之间加了短间隔，并在出错时提前停止。
    """

    WAPI = "http://wapi.kuwo.cn"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36")
    CLASSES = [("1", "华语男"), ("2", "华语女"), ("3", "华语组合"), ("4", "日韩男"), ("5", "日韩女"),
               ("6", "日韩组合"), ("7", "欧美男"), ("8", "欧美女"), ("9", "欧美组合"), ("0", "其他")]
    PIC_BASE = "http://img1.kuwo.cn/star/starheads/"

    def __init__(self):
        self.net = None

    def init(self, extend=""):
        pass

    @property
    def headers(self):
        return {"User-Agent": self.UA, "Referer": "http://www.kuwo.cn/"}

    def _get(self, url, headers=None):
        resp = self.net.req(url, {"timeout": TIMEOUT, "headers": dict(headers or self.headers)})
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp.get("error"), url))
        code = resp.get("code") or 0
        content = resp.get("content")
        if isinstance(content, (bytes, bytearray)):
            content = bytes(content).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return content or ""

    def _json(self, url, headers=None):
        text = self._get(url, headers)
        try:
            return json.loads(text)
        except Exception:
            raise RuntimeError("响应不是 JSON: %s" % url)

    @classmethod
    def _https(cls, url):
        url = str(url or "")
        if url.startswith("//"):
            return "https:" + url
        if url.startswith("http://"):
            return "https://" + url[7:]
        return url

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        return {"class": [{"type_id": k, "type_name": v} for k, v in self.CLASSES]}

    def homeVideoContent(self):
        return self.categoryContent("1", "1", False, {})

    # ---------- 分类（歌手列表） ----------
    def categoryContent(self, tid, pg, filter, extend):
        n = max(1, int(str(pg or 1)))
        root = self._json("%s/api/www/artist/artistInfo?category=%s&prefix=&pn=%d&rn=30"
                          % (self.WAPI, quote(str(tid)), n))
        data = root.get("data") or {}
        items = []
        for it in (data.get("artistList") or []):
            aid = str(it.get("id") or "")
            if not aid:
                continue
            pic = it.get("pic300") or it.get("pic") or it.get("pic120") or ""
            items.append({"vod_id": aid, "vod_name": str(it.get("name") or ""),
                          "vod_pic": self._https(pic), "vod_remarks": ""})
        total = int(data.get("total") or 0)
        pages = (total + 29) // 30 if total else (n if items else 1)
        return {"list": items, "page": n, "pagecount": max(n, pages), "limit": 30}

    # ---------- 详情（歌手 → 歌曲列表） ----------
    def _songs(self, artist_id, limit=300):
        songs = []
        for page in range(1, 11):
            root = None
            for attempt in range(3):          # wapi 有 429 频率限制：重试并退避
                try:
                    root = self._json("%s/api/www/artist/artistMusic?artistid=%s&pn=%d&rn=30"
                                      % (self.WAPI, quote(str(artist_id)), page))
                    break
                except Exception:
                    root = None
                    time.sleep(0.8 * (attempt + 1))
            if root is None:
                break
            rows = ((root.get("data") or {}).get("list") or [])
            if not rows:
                break
            for it in rows:
                name = re.sub(r"[$#]", "", str(it.get("name") or "")).strip()
                rid = str(it.get("rid") or "")
                if not name or not rid:
                    continue
                album = str(it.get("album") or "")
                label = ("%s - %s" % (name, album)) if album else name
                songs.append("%s$%s" % (label, rid))
                if len(songs) >= limit:
                    return songs
            time.sleep(0.6)
        return songs

    def detailContent(self, ids):
        result = []
        for vid in (ids or []):
            aid = str(vid or "").strip()
            if not aid:
                continue
            try:
                root = self._json("%s/api/www/artist/artist?artistid=%s" % (self.WAPI, quote(aid)))
            except Exception as exc:
                result.append({"vod_id": aid, "vod_name": "加载失败", "vod_pic": DEFAULT_PIC,
                               "vod_remarks": str(exc), "vod_play_from": "", "vod_play_url": ""})
                continue
            data = root.get("data") or {}
            name = str(data.get("name") or aid)
            pic = self._https(data.get("pic300") or data.get("pic") or "")
            info = _text(data.get("info") or "") or "暂无歌手简介"
            songs = self._songs(aid)
            vod = {
                "vod_id": aid,
                "vod_name": name,
                "vod_pic": pic or DEFAULT_PIC,
                "vod_year": "",
                "vod_area": str(data.get("country") or ""),
                "vod_actor": name,
                "vod_director": "",
                "vod_content": info,
                "type_name": "音乐",
                "vod_remarks": "歌曲: %d 首" % len(songs),
                "vod_play_from": "酷我音乐" if songs else "",
                "vod_play_url": "#".join(songs),
            }
            result.append(vod)
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        rid = str(id or "").strip()
        if "$" in rid:
            rid = rid.rsplit("$", 1)[1]
        if rid.startswith("MUSIC_"):
            rid = rid[6:]
        if not rid:
            return {"parse": 0, "msg": "播放 id 为空"}
        url = ("https://nmobi.kuwo.cn/mobi.s?f=web&user=0&source=kwplayer_ar_4.4.2.7_B_nuoweida_vh.apk"
               "&type=convert_url_with_sign&rid=%s&bitrate=128&format=mp3" % quote(rid))
        try:
            root = self._json(url, {"User-Agent": "Mozilla/5.0 (Linux; Android 10)",
                                    "Referer": "https://www.kuwo.cn/"})
        except Exception as exc:
            return {"parse": 0, "msg": "解析失败: %s" % exc}
        if int(root.get("code") or 0) != 200:
            return {"parse": 0, "msg": "接口返回 code=%s" % root.get("code")}
        play = str((root.get("data") or {}).get("url") or "")
        if not play.startswith("http"):
            return {"parse": 0, "msg": "未取得播放地址（可能需要 VIP）"}
        return {"parse": 0, "url": play,
                "header": {"User-Agent": "Mozilla/5.0 (Linux; Android 10)", "Accept": "*/*"}}

    # ---------- 搜索（歌手） ----------
    def searchContent(self, key, quick, pg="1"):
        kw = str(key or "").strip()
        if not kw:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0}
        n = max(1, int(str(pg or 1)))
        url = ("https://search.kuwo.cn/r.s?client=kt&pn=%d&rn=30&all=%s&vipver=1&ft=artist"
               "&encoding=utf8&rformat=json&mobi=1" % ((n - 1) * 30, quote(kw)))
        try:
            root = self._json(url)
        except Exception:
            return {"list": [], "page": n, "pagecount": 1, "limit": 0}
        base_pic = str(root.get("BASEPICPATH") or self.PIC_BASE)
        items = []
        for it in (root.get("abslist") or []):
            aid = str(it.get("ARTISTID") or it.get("DC_TARGETID") or "")
            if not aid:
                continue
            pic = str(it.get("hts_PICPATH") or "")
            if not pic and it.get("PICPATH"):
                pic = base_pic + str(it.get("PICPATH"))
            items.append({"vod_id": aid, "vod_name": str(it.get("ARTIST") or ""),
                          "vod_pic": self._https(pic),
                          "vod_remarks": "歌曲: %s 首" % str(it.get("SONGNUM") or "0")})
        total = int(root.get("TOTAL") or 0)
        pages = (total + 29) // 30 if total else (n if items else 1)
        return {"list": items, "page": n, "pagecount": max(n, pages), "limit": len(items) or 30}
