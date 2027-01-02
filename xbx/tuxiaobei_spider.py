"""TVBox 站点源 — 兔小贝儿歌（bd.tuxiaobei.com）— CatVodSpider Python 爬虫（jar: spider.jar → TuXiaoBei）。"""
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
    """兔小贝儿歌（bd.tuxiaobei.com），来源 jar/spider.jar → com.github.catvod.spider.TuXiaoBei。

    站点结构（2027-01-01 实测）：
      · 大类列表  GET /list/mip-data?typeId=&page=&callback=jsonp
                  → jsonp({data:{items[]{video_id,name,image,duration_string,play_num}}})
      · 小类专题  GET /subject/{id} → HTML 卡片：
                  href="/play/{id}" … mip-img src="…" … class="title">标题</p> … class="time">时长</span>
      · 详情/播放 GET /play/{video_id} → <h1>标题</h1>、video-src="…mp4"、poster="…"
      · 搜索      GET /search/index?key={kw} → HTML，与专题页同一套卡片正则
    vod_id 统一为 "<video_id>|||<tid>"；共 4 个大类 + 44 个小类（jar 内写死的表）。
    """

    BASE = "https://bd.tuxiaobei.com/"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36")
    BIG = [("2", "大类·儿歌"), ("3", "大类·故事"), ("4", "大类·国学"), ("25", "大类·启蒙")]
    SUBS = [
        ("17", "兔小贝原创儿歌"),
        ("16", "睡前儿歌"),
        ("1", "Everybody动起来"),
        ("2", "爸爸妈妈小时候的儿歌"),
        ("3", "宝宝吃饭香"),
        ("4", "乖宝宝不哭闹"),
        ("5", "好宝宝爱上学"),
        ("6", "欢快儿歌"),
        ("9", "经典儿歌"),
        ("10", "快乐的节日"),
        ("11", "快乐的童年"),
        ("12", "流行儿歌"),
        ("13", "美丽四季"),
        ("14", "男孩最爱"),
        ("15", "女孩最爱"),
        ("19", "我爱爸爸妈妈"),
        ("20", "我的动物朋友"),
        ("21", "我的祖国和我"),
        ("22", "舞蹈音乐"),
        ("23", "英文儿歌"),
        ("24", "粤语儿歌"),
        ("25", "早教好习惯"),
        ("56", "放暑假啦"),
        ("57", "我能照顾好自己"),
        ("58", "画一个梦"),
        ("59", "哆啦A梦的神奇口袋"),
        ("60", "你是我的小天使"),
        ("61", "最动听的笑声"),
        ("62", "许个愿吧"),
        ("63", "阳光下的我们"),
        ("89", "智慧成语故事"),
        ("90", "名人成语故事"),
        ("88", "励志成语故事"),
        ("87", "神话成语故事"),
        ("39", "古诗启蒙"),
        ("43", "三字经"),
        ("46", "弟子规"),
        ("48", "千字文"),
        ("54", "十万个为什么"),
        ("55", "神奇的大自然"),
        ("50", "英语宝典"),
        ("51", "数学课堂"),
        ("53", "动物奇缘"),
        ("84", "安全教育")
    ]
    CARD_RE = re.compile(r'href="/play/(\d+)"[\s\S]*?mip-img[^>]+src="([^"]+)"[\s\S]*?'
                         r'class="title">([^<]+)</p>[\s\S]*?class="time">([^<]+)</span>')

    def __init__(self):
        self.net = None

    def init(self, extend=""):
        ext = str(extend or "").strip()
        if ext:
            part = ext.split("$$$")[0].strip()
            if part.startswith("http") and len(part) > 7:
                self.BASE = part if part.endswith("/") else part + "/"

    @property
    def headers(self):
        return {"User-Agent": self.UA, "Referer": self.BASE,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}

    def _get(self, path):
        url = path if path.startswith("http") else self.BASE + path.lstrip("/")
        resp = self.net.req(url, {"timeout": 25000, "headers": dict(self.headers)})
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
    def _pic(url):
        url = str(url or "").strip()
        return ("https:" + url) if url.startswith("//") else url

    @staticmethod
    def _split(vid):
        raw = str(vid or "")
        if "|||" in raw:
            return raw.split("|||")[0], raw.split("|||")[1]
        return raw, "api_2"

    def _cards_from_html(self, html, tid):
        items, seen = [], set()
        for m in self.CARD_RE.finditer(str(html or "")):
            pid = m.group(1)
            if pid in seen:
                continue
            seen.add(pid)
            items.append({"vod_id": pid + "|||" + tid, "vod_name": _text(m.group(3)),
                          "vod_pic": self._pic(m.group(2)), "vod_remarks": _text(m.group(4))})
        if items:
            return items
        for m in re.finditer(r'href="/play/(\d+)"', str(html or "")):
            pid = m.group(1)
            if pid in seen:
                continue
            seen.add(pid)
            items.append({"vod_id": pid + "|||" + tid, "vod_name": "视频 " + pid,
                          "vod_pic": "", "vod_remarks": ""})
        return items

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        classes = [{"type_id": "api_" + k, "type_name": v} for k, v in self.BIG]
        classes += [{"type_id": "sub_" + k, "type_name": v} for k, v in self.SUBS]
        return {"class": classes}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        tid = str(tid or "")
        n = max(1, int(str(pg or 1)))
        if tid.startswith("api_"):
            raw = self._get("/list/mip-data?typeId=%s&page=%d&callback=jsonp"
                            % (quote(tid[4:]), n)).strip()
            m = re.match(r"^jsonp\((.*)\);?$", raw, re.S)
            if m:
                raw = m.group(1)
            try:
                data = json.loads(raw or "{}")
            except Exception:
                raise RuntimeError("列表数据不是 JSON")
            items = []
            for it in ((data.get("data") or {}).get("items") or []):
                vid = str(it.get("video_id") or "")
                if not vid or vid == "0":
                    continue
                remark = str(it.get("duration_string") or it.get("play_num") or "")
                items.append({"vod_id": vid + "|||" + tid,
                              "vod_name": str(it.get("name") or ""),
                              "vod_pic": self._pic(it.get("image")),
                              "vod_remarks": remark})
            return {"list": items, "page": n, "pagecount": n if not items else n + 1,
                    "limit": len(items) or 20}
        if tid.startswith("sub_"):
            if n > 1:
                return {"list": [], "page": n, "pagecount": 1, "limit": 0}
            html = self._get("/subject/" + tid[4:])
            items = self._cards_from_html(html, tid)
            return {"list": items, "page": 1, "pagecount": 1, "limit": len(items)}
        return {"list": [], "page": n, "pagecount": 1, "limit": 0}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        kw = str(key or "").strip()
        if not kw:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0}
        try:
            html = self._get("/search/index?key=" + quote(kw))
        except Exception:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0}
        items = self._cards_from_html(html, "api_2")
        return {"list": items, "page": 1, "pagecount": 1, "limit": len(items) or 20}

    # ---------- 详情 ----------
    def _play_info(self, vid):
        html = self._get("/play/" + quote(str(vid)))
        name = ""
        m = re.search(r"<h1[^>]*>([^<]+)</h1>", html, re.S)
        if m:
            name = _text(m.group(1))
        if not name:
            m = re.search(r"<title>([^<]+)</title>", html, re.S)
            if m:
                name = _text(m.group(1)).split("-")[0].split("_")[0].strip()
        mp4 = ""
        m = re.search(r'video-src="(https://resource-cdn\.tuxiaobei\.com/[^"]+\.mp4)"', html)
        if m:
            mp4 = m.group(1)
        if not mp4:
            found = re.findall(r"https://resource-cdn\.tuxiaobei\.com/video/[^\"'\s]+\.mp4", html)
            if found:
                mp4 = found[0]
        poster = ""
        m = re.search(r'poster="(https://resource-cdn\.tuxiaobei\.com/[^"]+)"', html)
        if m:
            poster = m.group(1)
        if not poster:
            found = re.findall(r"https://resource-cdn\.tuxiaobei\.com/video/[^\"'\s]+\.(?:png|jpg|webp)", html)
            if found:
                poster = found[0]
        return name, poster, mp4

    def detailContent(self, ids):
        result = []
        for raw in (ids or []):
            vid, _tid = self._split(raw)
            if not vid:
                continue
            try:
                name, poster, mp4 = self._play_info(vid)
            except Exception as exc:
                result.append({"vod_id": str(raw), "vod_name": "加载失败", "vod_pic": DEFAULT_PIC,
                               "vod_remarks": str(exc), "vod_play_from": "", "vod_play_url": ""})
                continue
            vod = {
                "vod_id": str(raw),
                "vod_name": name or ("视频 " + vid),
                "vod_pic": poster or DEFAULT_PIC,
                "vod_year": "",
                "vod_area": "",
                "vod_actor": "",
                "vod_director": "",
                "vod_content": name or "",
                "type_name": "儿歌",
                "vod_remarks": "",
                "vod_play_from": "兔小贝" if mp4 else "",
                "vod_play_url": ((name or "播放") + "$" + mp4) if mp4 else "",
            }
            if not mp4:
                vod["vod_remarks"] = "未找到 mp4 地址"
            result.append(vod)
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        url = str(id or "").strip()
        if url.startswith("http"):
            return {"parse": 0, "url": url,
                    "header": {"User-Agent": self.UA, "Referer": "https://www.tuxiaobei.com/"}}
        vid, _tid = self._split(url)
        try:
            _name, _poster, mp4 = self._play_info(vid)
        except Exception as exc:
            return {"parse": 0, "msg": "解析失败: %s" % exc}
        if not mp4:
            return {"parse": 0, "msg": "未找到 mp4 地址"}
        return {"parse": 0, "url": mp4,
                "header": {"User-Agent": self.UA, "Referer": "https://www.tuxiaobei.com/"}}
