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
    """哔嘀影视（Bdys）— yjys.me，HTML 模板站。

    来源：jar/XYQ.jar → com.github.catvod.spider.Bdys（反编译完整，0 个失败方法）。
    说明：本文件的 categoryContent / homeContent / 列表选择器来自反编译常量与代码；
    detailContent / playerContent 因 jadx 下载中断未能逐行核对，按解出的常量与选择器还原，
    若字段对不上请以 App 实测为准（见 README 的已知限制）。

    - 站点根默认 https://www.yjys.me，ext 非空时覆盖；
    - homeContent：分类映射 {"全部":"a","电影":"0","电视剧":"1"}，
      filters 用 Java 内置 JSON（"0" 下有「类型」s 键：全部/动作/爱情/喜剧/科幻…）；
    - categoryContent：
        · 无筛选：tid=="0" → /s/all/<页码>?&order=0；否则 /s/all/<页码>?&type=<tid>&order=0；
        · 有筛选：/s/<s>/<页码>?&type=<tid>&area=&year=&order=，
          再用 extend 替换 {s}/{area}/{year}/{order}（值做 URL 编码），
          最后做 4 轮清理：{s}→all、有 {area} 就删 "&area={area}"、有 {year} 就删 "&year={year}"、{order}→0；
        · 条目 `div.col-lg-8`：标题 h3.mb-0、封面 img.w-100@src、副标题 p.mb-0、链接 a.d-block@href；
          链接含 JSESSIONID 时截到分号为止；
        · 页面含「没有找到您想要的结果哦」时回空列表；满 24 条则 pagecount=页码+1；
    - searchContent：`div.row.row-cards` → `div.col-4.rows-md-7`，标题 h3.card-title；
    - detailContent：封面 `div.col-md-auto img`、标题 `h1.d-none.d-md-block`、
      简介 `div.card.collapse > div.card-body`、类型 `span.badge.bg-purple-lt`；
      年份/地区/演员/导演用「类型：」「更新时间：」「地区」「豆瓣」「导演：」「主演：」等标记截取；
    - playerContent：线路取 `a.btn.btn-square` /「播放列表」，集用 $ 与 # 组装，线路间 $$$。
    """

    SITE_DEFAULT = "https://www.yjys.me"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/94.0.4606.54 Safari/537.36")
    CLASS_MAP = {"全部": "a", "电影": "0", "电视剧": "1"}
    FILTERS = {
        "0": [{"key": "s", "name": "类型", "value": [
            {"n": "全部", "v": "all"}, {"n": "动作", "v": "dongzuo"}, {"n": "爱情", "v": "aiqing"},
            {"n": "喜剧", "v": "xiju"}, {"n": "科幻", "v": "kehuan"}, {"n": "恐怖", "v": "kongbu"},
            {"n": "战争", "v": "zhanzheng"}, {"n": "剧情", "v": "juqing"}, {"n": "动画", "v": "donghua"},
            {"n": "纪录", "v": "jilu"}]}],
    }
    MAX_PAGE = 2147483647

    def __init__(self):
        self.net = None
        self.site = self.SITE_DEFAULT
        self.referer = self.SITE_DEFAULT + "/"

    def init(self, extend=""):
        ext = str(extend or "").strip()
        if ext:
            self.site = ext.rstrip("/")
            self.referer = self.site + "/"

    def _headers(self):
        return {"User-Agent": self.UA, "Referer": self.referer}

    def _get(self, url, referer=None):
        headers = self._headers()
        if referer:
            headers["Referer"] = referer
        resp = self.net.req(url, {"timeout": TIMEOUT, "headers": headers})
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp["error"], url))
        if (resp.get("code") or 0) >= 400:
            raise RuntimeError("HTTP %s: %s" % (resp.get("code"), url))
        return resp.get("content") or ""

    # ================= 入口：分类 =================
    def homeContent(self, filter):
        classes = [{"type_id": v, "type_name": k} for k, v in self.CLASS_MAP.items()]
        result = {"class": classes}
        if filter:
            result["filters"] = self.FILTERS
        return result

    @staticmethod
    def _clean_filters(url):
        for _ in range(4):
            if "{s}" in url:
                url = url.replace("{s}", "all")
            elif "{area}" in url:
                url = url.replace("&area={area}", "")
            elif "{year}" in url:
                url = url.replace("&year={year}", "")
            elif "{order}" in url:
                url = url.replace("{order}", "0")
            else:
                break
        return url

    def categoryContent(self, tid, pg, filter, extend):
        n = int(str(pg or 1))
        base = self.site + "/s/"
        ex = extend if isinstance(extend, dict) else {}
        if not ex:
            if str(tid) == "0":
                url = base + "all/%d?&order=0" % n
            else:
                url = base + "all/%d?&type=%s&order=0" % (n, tid)
        else:
            if str(tid) == "0":
                url = base + "{s}/%d?&area={area}&year={year}&order={order}" % n
            else:
                url = base + "{s}/%d?&type=%s&area={area}&year={year}&order={order}" % (n, tid)
            for k, v in ex.items():
                if str(v):
                    url = url.replace("{" + str(k) + "}", quote(str(v)))
            url = self._clean_filters(url)
        self.referer = url
        html = self._get(url)
        items = []
        if "没有找到您想要的结果哦" not in html:
            for box in _select(html, "div.col-lg-8"):
                links = _select(box, "a.d-block")
                if not links:
                    continue
                href = _attr(links[0], "href")
                if not href:
                    continue
                if "JSESSIONID" in href:
                    href = href.split(";", 1)[0]
                title = _select(box, "h3.mb-0")
                img = _select(box, "img.w-100")
                remark = _select(box, "p.mb-0")
                items.append({"vod_id": href if href.startswith("http") else self.site + href,
                              "vod_name": _text(title[0]) if title else _text(links[0]),
                              "vod_pic": _attr(img[0], "src") if img else "",
                              "vod_remarks": _text(remark[0]) if remark else ""})
        pagecount = n + 1 if len(items) == 24 else n
        return {"list": items, "page": n, "pagecount": pagecount,
                "limit": len(items), "total": self.MAX_PAGE}

    # ================= 入口：搜索 =================
    def searchContent(self, key, quick, pg="1"):
        wd = str(key or "").strip()
        n = int(str(pg or 1))
        if not wd:
            return {"list": [], "page": n, "pagecount": n, "limit": 0}
        html = self._get("%s/s/%s?&order=0&page=%d" % (self.site, quote(wd), n))
        items = []
        for box in _select(html, "div.row.row-cards"):
            for card in _select(box, "div.col-4.rows-md-7"):
                title = _select(card, "h3.card-title")
                links = _select(card, "a")
                if not links or not title:
                    continue
                href = _attr(links[0], "href")
                if not href:
                    continue
                items.append({"vod_id": href if href.startswith("http") else self.site + href,
                              "vod_name": _text(title[0]), "vod_pic": "", "vod_remarks": ""})
        return self.page(items, n, 20)

    # ================= 入口：详情（按常量还原，未经逐行核对） =================
    def _marker(self, html, left, right=None):
        m = re.search(re.escape(left), html)
        if not m:
            return ""
        pos = m.end()
        if right:
            m2 = re.search(re.escape(right), html[pos:])
            return self._clean(html[pos:pos + m2.start()] if m2 else html[pos:pos + 200])
        return self._clean(html[pos:pos + 200])

    def detailContent(self, ids):
        result = []
        for vid in ids:
            url = vid if str(vid).startswith("http") else self.site + str(vid)
            html = self._get(url, self.referer)
            pics = _select(html, "div.col-md-auto img")
            pic = _attr(pics[0], "src") if pics else ""
            titles = _select(html, "h1.d-none.d-md-block")
            name = _text(titles[0]) if titles else ""
            body = _select(html, "div.card.collapse > div.card-body")
            content = _text(body[0]) if body else ""
            badges = _select(html, "span.badge.bg-purple-lt")
            type_name = _text(badges[0]) if badges else self._marker(html, "类型：")
            vod = {"vod_id": url, "vod_name": name, "vod_pic": pic,
                   "type_name": type_name,
                   "vod_year": self._marker(html, "更新时间："),
                   "vod_area": self._marker(html, "地区：") or self._marker(html, "地区"),
                   "vod_actor": self._marker(html, "主演："),
                   "vod_director": self._marker(html, "导演："),
                   "vod_content": content, "vod_remarks": "",
                   "vod_play_from": "", "vod_play_url": ""}
            froms, urls = [], []
            for i, btn in enumerate(_select(html, "a.btn.btn-square")):
                label = _text(btn) or ("线路%d" % (i + 1))
                href = _attr(btn, "href")
                if href:
                    froms.append(label)
                    urls.append(href)
            if not froms:
                vod["msg"] = "未解析到播放线路（detailContent 为按常量还原，可能需按站点结构调整）"
            vod["vod_play_from"] = "$$$".join(froms)
            vod["vod_play_url"] = "$$$".join(urls)
            result.append(vod)
        return {"list": result}

    # ================= 入口：播放 =================
    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "")
        if raw.startswith(("tvbox", "ed2k", "magnet")):
            return {"url": raw, "parse": 0, "playUrl": ""}
        return {"url": raw, "parse": 1, "playUrl": "", "header": {"User-Agent": self.UA}}
