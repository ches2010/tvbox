"""TVBox 站点源 — AV时间（avtime.tv）— CatVodSpider Python 爬虫（jar: pg23_spider.jar → AvTime）。"""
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
    """AV时间（avtime.tv），来源 jar/pg23_spider.jar → com.github.catvod.spider.AvTime。

    站点结构（2027-01-01 实测）：
      · macCMS + wntheme27 模板，服务端渲染 HTML；
      · 首页 / ；分类列表 /vodshow/{tid}--------{pg}---/ ；搜索 /vodsearch/-------------/?wd={kw}
        （分页 /vodsearch/{kw}----------{pg}---/）
      · 列表项：a.card（首页）/ a.card-item（列表/搜索）> .card-box
          img.lazyload@data-src 封面、.desc 标题、.read span 第二个是观看数、.play-time 时长
      · 详情与播放同一个地址 /vodplay/{id}-{sid}-{nid}/，页面内
          var player_aaaa = {...} 的 url 就是 m3u8 直链；vod_data 里有 vod_name/vod_actor/vod_director/vod_class
      · 剧集：ul.play-plays-list > li > a（文本是 "HD" / 集数）
      · 顶层 6 个分类是 jar 里写死的子分类表（chsub/chinese/japan/japanun/oversea/ani），
        点击后展示对应子分类；子分类 id 即 macCMS 的 type id（28/20/21/...）。
    """

    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")

    PSEUDO = [
        ("chsub", "中文字幕", "28:最新中文,51:日本中字"),
        ("chinese", "国产", "20:最新国产,26:国产精品,27:国产传媒,29:自拍偷拍,90:野合车震,91:网曝系列"),
        ("japan", "日本有码",
         "21:最新日本有码,101:日本有码精品,48:美乳巨乳,50:丝袜美腿,46:口爆颜射,93:多人运动,"
         "52:制服诱惑,31:人妻熟女,58:cosplay,47:萝莉少女,53:女同,32:SM,45:熟女,49:强奸,56:学生,66:未亡人"),
        ("japanun", "日本无码", "22:最新日本无码,62:无码VR,102:无码精品,111:无码破解"),
        ("oversea", "欧美", "23:最新欧美,63:人妖,64:男同,65:女同,104:欧美精品"),
        ("ani", "动漫", "24:最新动漫,103:动漫精品"),
    ]

    def __init__(self):
        self.base = "https://avtime.tv/"
        self.net = None

    def init(self, extend=""):
        ext = str(extend or "").strip()
        if ext:
            part = ext.split("$$$")[0].strip()
            if part.startswith("http") and len(part) > 7:
                self.base = part if part.endswith("/") else part + "/"
        if self.net is not None and hasattr(self.net, "getUserAgent"):
            ua = self.net.getUserAgent()
            if ua:
                self.UA = str(ua)

    @property
    def headers(self):
        return {
            "User-Agent": self.UA,
            "Referer": self.base,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }

    def _get(self, path):
        url = path if path.startswith("http") else self.base + path.lstrip("/")
        r = self.net.req(url, {"timeout": TIMEOUT, "headers": dict(self.headers)})
        if r.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (r.get("error"), url))
        code = r.get("code") or 0
        c = r.get("content")
        if isinstance(c, (bytes, bytearray)):
            c = bytes(c).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return c or ""

    # ---------- 解析 ----------
    @staticmethod
    def _cards(html):
        items, seen = [], set()
        for m in re.finditer(r'<a\b[^>]*href="(/vodplay/[^"]+)"[^>]*>(.*?)</a>', str(html or ""), re.S):
            href, inner = m.group(1), m.group(2)
            if "card-box" not in inner or href in seen:
                continue
            seen.add(href)
            title = ""
            tm = re.search(r'class="desc"[^>]*>(.*?)</div>', inner, re.S)
            if tm:
                title = _text(tm.group(1))
            pic = ""
            pm = re.search(r'<img\b[^>]*data-src="([^"]+)"', inner)
            if pm:
                pic = pm.group(1)
            remark = ""
            rm = re.search(r'class="play-time"[^>]*>(.*?)</div>', inner, re.S)
            if rm:
                remark = _text(rm.group(1))
            if not remark:
                spans = re.findall(r"<span[^>]*>([^<]*)</span>", inner)
                remark = _text(spans[-1]) if spans else ""
            items.append({"vod_id": href, "vod_name": title, "vod_pic": pic,
                          "vod_remarks": remark})
        return items

    @staticmethod
    def _pagecount(html):
        nums = [int(x) for x in re.findall(r"-{6,}(\d+)-{3}/", str(html or ""))]
        return max(nums) if nums else 1

    # ---------- 首页 ----------
    def homeVideoContent(self):
        return {"list": self._cards(self._get("/"))}

    def homeContent(self, filter=False):
        classes = [{"type_id": k, "type_name": n} for k, n, _ in self.PSEUDO]
        data = {"class": classes}
        try:
            data["list"] = self._cards(self._get("/"))
        except Exception:
            data["list"] = []
        return data

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        tid = str(tid or "").strip()
        n = max(1, int(str(pg or 1)))
        for key, name, subs in self.PSEUDO:
            if tid == key:
                if n > 1:
                    return {"list": [], "page": n, "pagecount": 1, "limit": 0}
                items = []
                for part in subs.split(","):
                    if ":" not in part:
                        continue
                    sid, sname = part.split(":", 1)
                    items.append({"vod_id": sid.strip(), "vod_name": sname.strip(),
                                  "vod_pic": "", "vod_remarks": "", "vod_tag": "folder"})
                return {"list": items, "page": 1, "pagecount": 1, "limit": len(items)}
        html = self._get("/vodshow/%s--------%d---/" % (tid, n))
        items = self._cards(html)
        return {"list": items, "page": n, "pagecount": self._pagecount(html),
                "limit": len(items) or 20}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        kw = str(key or "").strip()
        n = max(1, int(str(pg or 1)))
        if not kw:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0}
        if n <= 1:
            path = "/vodsearch/-------------/?wd=" + quote(kw)
        else:
            path = "/vodsearch/%s----------%d---/" % (quote(kw), n)
        html = self._get(path)
        items = self._cards(html)
        return {"list": items, "page": n, "pagecount": self._pagecount(html),
                "limit": len(items) or 20}

    # ---------- 详情 ----------
    @staticmethod
    def _player_json(html):
        m = re.search(r"var\s+player_aaaa\s*=\s*(\{.*?\})\s*</script>", str(html or ""), re.S)
        if not m:
            return {}
        try:
            return json.loads(m.group(1))
        except Exception:
            return {}

    def detailContent(self, ids):
        result = []
        for vid in (ids or []):
            path = str(vid or "").strip()
            if not path:
                continue
            html = self._get(path)
            pj = self._player_json(html)
            vd = pj.get("vod_data") or {}
            name = str(vd.get("vod_name") or "").strip()
            if not name:
                tm = re.search(r"<title>(.*?)</title>", html, re.S)
                name = _text(tm.group(1)).split("|")[0].strip() if tm else ""
            blocks = re.findall(r'<ul class="play-plays-list[^"]*">(.*?)</ul>', html, re.S)
            froms, urls = [], []
            for i, blk in enumerate(blocks):
                eps = []
                for am in re.finditer(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', blk, re.S):
                    label = _text(am.group(2)) or ("第%d集" % (len(eps) + 1))
                    eps.append("%s$%s" % (label, am.group(1)))
                if eps:
                    froms.append("线路%d" % (i + 1) if len(blocks) > 1 else "AvTime")
                    urls.append("#".join(eps))
            if not urls and pj.get("url"):
                froms.append("AvTime")
                urls.append("HD$" + path)
            vod = {
                "vod_id": path,
                "vod_name": name,
                "vod_pic": DEFAULT_PIC,
                "vod_year": "",
                "vod_area": "",
                "vod_actor": str(vd.get("vod_actor") or ""),
                "vod_director": str(vd.get("vod_director") or ""),
                "vod_content": name,
                "type_name": str(vd.get("vod_class") or ""),
                "vod_play_from": "$$$".join(froms),
                "vod_play_url": "$$$".join(urls),
            }
            if not vod["vod_play_url"]:
                vod["vod_remarks"] = "无播放源"
            result.append(vod)
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        path = str(id or "").strip()
        header = {"User-Agent": self.UA, "Referer": self.base}
        try:
            html = self._get(path)
            pj = self._player_json(html)
            url = str(pj.get("url") or "").strip()
            if url:
                return {"parse": 0, "url": url, "header": header}
        except Exception as exc:
            return {"parse": 0, "msg": "解析失败: %s" % exc}
        return {"parse": 0, "url": path if path.startswith("http") else self.base + path.lstrip("/"),
                "header": header}
