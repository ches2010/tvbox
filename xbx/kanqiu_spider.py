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
    """看球直播（88kanqiu.tw）。

    来源：jar/custom_spider.jar → com.github.catvod.spider.Kanqiu（字符串明文）。
    站点结构：
      · 首页 4 个分类：全部直播 ""、篮球直播 "1"、足球直播 "8"、其他直播 "21"
        筛选（filters）只对 1/8/29 生效：cateId → NBA/CBA/篮球综合/纬来体育、英超/西甲/...、网球/斯洛克/MLB/UFC/NFL/CCTV5
      · 分类页 {base}/match/{cateId}/live（空则 {base}）
        列表 .list-group-item：.btn.btn-primary@href → 详情（vod_id=base+href）、
        .row.d-none 文本（空则整块文本）、.col-xs-1 img@src（相对则拼 base，空则占位图）、.btn.btn-primary 文本为 remarks
      · 详情：GET {vod_id}-url → JSON.data，去掉前 6 和后 2 个字符后 base64 解码 → links[{name,url}]
        url 里把 # 换成 ***（TVBox 解析约定），播放时换回
      · 播放：parse=1，url 即链接（*** 换回 #）
    base 可由 init(extend) 覆盖（jar: a = str）；默认 http://www.88kanqiu.tw。
    站点在沙箱内未验证可达，需 App 实测。
    """

    BASE_DEFAULT = "http://www.88kanqiu.tw"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
    HEADERS = {"User-Agent": UA}
    CLASSES = [
        ("", "全部直播"), ("1", "篮球直播"), ("8", "足球直播"), ("21", "其他直播"),
    ]
    FILTERS = {
        "1": [{"key": "cateId", "name": "类型", "value": [
            {"n": "NBA", "v": "1"}, {"n": "CBA", "v": "2"},
            {"n": "篮球综合", "v": "4"}, {"n": "纬来体育", "v": "21"}]}],
        "8": [{"key": "cateId", "name": "类型", "value": [
            {"n": "英超", "v": "8"}, {"n": "西甲", "v": "9"}, {"n": "意甲", "v": "10"},
            {"n": "欧冠", "v": "12"}, {"n": "欧联", "v": "13"}, {"n": "德甲", "v": "14"},
            {"n": "法甲", "v": "15"}, {"n": "欧国联", "v": "16"}, {"n": "足总杯", "v": "27"},
            {"n": "国王杯", "v": "33"}, {"n": "中超", "v": "7"}, {"n": "亚冠", "v": "11"},
            {"n": "足球综合", "v": "23"}, {"n": "欧协联", "v": "28"}, {"n": "美职联", "v": "26"}]}],
        "29": [{"key": "cateId", "name": "类型", "value": [
            {"n": "网球", "v": "29"}, {"n": "斯洛克", "v": "30"}, {"n": "MLB", "v": "38"},
            {"n": "UFC", "v": "32"}, {"n": "NFL", "v": "25"}, {"n": "CCTV5", "v": "18"}]}],
    }

    def __init__(self):
        self.net = None
        self.base = self.BASE_DEFAULT

    def init(self, extend=None):
        if extend:
            self.base = str(extend).strip()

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

    def homeContent(self, filter):
        classes = [{"type_id": t, "type_name": n} for t, n in self.CLASSES]
        return {"class": classes, "filters": self.FILTERS}

    def categoryContent(self, tid, pg, filter, extend):
        ext = extend or {}
        cate = ext.get("cateId") or tid or ""
        url = self.base + ("" if not str(cate) else "/match/%s/live" % cate)
        html = self._get(url)
        items = []
        for box in _select(html, ".list-group-item"):
            btn = _select(box, ".btn.btn-primary")
            href = _attr(btn[0], "href") if btn else ""
            remarks = _text(btn[0]) if btn else ""
            row = _select(box, ".row.d-none")
            name = _text(row[0]) if row else ""
            if not name:
                name = _text(box)
            col = _select(box, ".col-xs-1")
            pic = ""
            if col:
                imgs = _select(col[0], "img")
                pic = _attr(imgs[0], "src") if imgs else ""
            if not pic:
                pic = "https://pic.imgdb.cn/item/657673d6c458853aeff94ab9.jpg"
            if not pic.startswith("http"):
                pic = self.base + pic
            if not href:
                continue
            items.append({"vod_id": self.base + href, "vod_name": name, "vod_pic": pic, "vod_remarks": remarks})
        return {"list": items, "page": 1, "pagecount": 1, "limit": len(items), "total": len(items)}

    def detailContent(self, ids):
        result = []
        for vid in ids:
            url = str(vid)
            if url == self.base:
                raise RuntimeError("比赛尚未开始")
            data = ""
            try:
                raw = self._get(url + "-url")
                obj = json.loads(raw)
                data = str(obj.get("data") or "")
                b64 = data[6:]
                if len(b64) >= 2:
                    b64 = b64[:-2]
                dec = base64.b64decode(b64)
                arr = json.loads(dec.decode("utf-8", "replace")).get("links") or []
            except Exception:
                arr = []
            eps = []
            for it in arr:
                nm = str(it.get("name") or "播放")
                u = str(it.get("url") or "").replace("#", "***")
                if u:
                    eps.append("%s$%s" % (nm, u))
            result.append({
                "vod_id": url,
                "vod_play_from": "Qile",
                "vod_play_url": "#".join(eps),
            })
        return {"list": result}

    def playerContent(self, flag, id, vipFlags):
        return {"parse": 1, "url": str(id or "").replace("***", "#"),
                "header": json.dumps(self.HEADERS), "jx": "", "playUrl": ""}

    def searchContent(self, key, quick, pg="1"):
        return {"list": [], "page": 1, "pagecount": 1, "limit": 0}
