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
    """酷狗音乐榜单（kugou.com/yy/rank）。

    来源：jar/custom_spider.jar → com.github.catvod.spider.Kugou（字符串明文，走 merge/* 库）。
    站点结构（HTML）：
      · 首页固定三个榜单分类：热门榜单 6666|0、特色音乐榜 33162|1、全球榜 4681|2
      · 榜单页 https://www.kugou.com/yy/rank/home/1-<cate>.html?from=rank
        列表：.pc_rank_sidebar（第 index 个）下的 ul li a → href + title 属性
      · 详情页（vod_id 即榜单/歌单 href）：
        .pc_temp_songlist ul li → a.pc_temp_songname（text 名 + href 播放页）
        .pc_temp_title h3（标题）、.rank_update（更新时间）
        播放线路固定 "Qile"，vod_play_url 用 # 连接，条目为 歌名$href
      · 播放：直接把详情里的 href 作为 url（parse=1），带 Chrome UA
    注意：原 jar 的 homeContent 把类别名数组误塞进 list 字段；本实现只回 class，不伪造 list。
    站点在沙箱内未验证可达（dm84 同批的 custom_spider.jar 站点多不可达），需 App 实测。
    """

    BASE = "https://www.kugou.com"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
    HEADERS = {"User-Agent": UA}
    HOME_CLASSES = [
        ("6666|0", "热门榜单"),
        ("33162|1", "特色音乐榜"),
        ("4681|2", "全球榜"),
    ]

    def __init__(self):
        self.net = None

    def init(self, extend=None):
        pass

    def _get(self, url):
        r = self.net.req(url, {"timeout": TIMEOUT, "headers": dict(self.HEADERS)})
        if r.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (r.get("error"), url))
        code = r.get("code") or 0
        c = r.get("content")
        if isinstance(c, (bytes, bytearray)):
            c = bytes(c).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return c or ""

    # ---------- 首页 ----------
    def homeContent(self, filter):
        classes = [{"type_id": tid, "type_name": name} for tid, name in self.HOME_CLASSES]
        return {"class": classes}

    # ---------- 榜单列表 ----------
    def categoryContent(self, tid, pg, filter, extend):
        parts = str(tid).split("|")
        cate = parts[0] if parts else ""
        idx = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
        ext = extend or {}
        if ext.get("cateId"):
            cate = str(ext.get("cateId"))
        url = "https://www.kugou.com/yy/rank/home/1-%s.html?from=rank" % cate
        html = self._get(url)
        sidebars = _select(html, ".pc_rank_sidebar")
        items = []
        if sidebars:
            block = sidebars[idx] if idx < len(sidebars) else sidebars[0]
            for a in _select(block, "ul li a"):
                href = _attr(a, "href")
                name = _attr(a, "title") or _text(a)
                if href:
                    items.append({"vod_id": href, "vod_name": name})
        return {"list": items, "page": int(pg), "pagecount": 1, "limit": len(items), "total": len(items)}

    # ---------- 榜单详情 ----------
    def detailContent(self, ids):
        result = []
        for vid in ids:
            url = str(vid)
            html = self._get(url)
            title_nodes = _select(html, ".pc_temp_title h3")
            title = _text(title_nodes[0]) if title_nodes else ""
            upd_nodes = _select(html, ".rank_update")
            upd = _text(upd_nodes[0]) if upd_nodes else ""
            eps = []
            for li in _select(html, ".pc_temp_songlist ul li"):
                a = _select(li, "a.pc_temp_songname")
                if not a:
                    continue
                href = _attr(a[0], "href")
                name = _text(a[0])
                if href:
                    eps.append("%s$%s" % (name or "播放", href))
            result.append({
                "vod_id": url,
                "vod_name": title,
                "vod_remarks": upd,
                "vod_play_from": "Qile",
                "vod_play_url": "#".join(eps),
            })
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        return {"parse": 1, "url": str(id or ""), "header": json.dumps(self.HEADERS), "jx": "", "playUrl": ""}

    # ---------- 搜索（jar 无 searchContent） ----------
    def searchContent(self, key, quick, pg="1"):
        return {"list": [], "page": int(str(pg or 1)), "pagecount": 1, "limit": 0}
