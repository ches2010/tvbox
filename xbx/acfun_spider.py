"""TVBox 站点源 — ACFun（www.acfun.cn）— CatVodSpider Python 爬虫（jar: spider.jar → ACFun）。"""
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
    """ACFun（www.acfun.cn），来源 jar/spider.jar → com.github.catvod.spider.ACFun。

    接口（2027-01-01 实测通过）：
      · 导航   GET  /rest/pc-direct/page/queryNavigators            → data[]{cid,navName}
      · 排行   GET  /rest/pc-direct/rank/channel?channelId=&rankLimit=30&rankPeriod=DAY → rankList[]
      · 分类   POST /rest/pc-direct/channel/resource/query/match
               form {sortField:rankScore, channelId, page}         → feed[]{dougaId,title,coverUrl,user}
      · 详情   GET  /v/ac{dougaId} → 页面内 window.videoInfo = {…}（JSON，需按大括号配对截取）
      · 播放   POST /rest/pc-direct/play/playInfo/ksPlayJson
               form {resourceId, resourceType:2} → playInfo.ksPlayJson 字符串
               → adaptationSet[0].representation[]{qualityType, backupUrl[]}
    注意：query/match 与 ksPlayJson 都必须走 POST 表单（GET 会返回 result=11 网络错误）。
    """

    BASE = "https://www.acfun.cn"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36")

    def __init__(self):
        self.net = None

    def init(self, extend=""):
        pass

    @property
    def headers(self):
        return {"User-Agent": self.UA, "Referer": self.BASE + "/", "Accept": "application/json"}

    def _req(self, path, form=None):
        url = path if path.startswith("http") else self.BASE + path
        opts = {"timeout": TIMEOUT, "headers": dict(self.headers)}
        if form is not None:
            opts["method"] = "POST"
            opts["body"] = "&".join("%s=%s" % (quote(str(k)), quote(str(v))) for k, v in form.items())
            opts["headers"]["Content-Type"] = "application/x-www-form-urlencoded"
        resp = self.net.req(url, opts)
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp.get("error"), url))
        code = resp.get("code") or 0
        content = resp.get("content")
        if isinstance(content, (bytes, bytearray)):
            content = bytes(content).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        return content or ""

    def _json(self, path, form=None):
        text = self._req(path, form)
        try:
            return json.loads(text or "{}")
        except Exception:
            raise RuntimeError("响应不是 JSON: %s" % path)

    @staticmethod
    def _cards(rows, id_key, name_key, pic_key, tag_key=None):
        items = []
        for it in (rows or []):
            if not isinstance(it, dict):
                continue
            vid = str(it.get(id_key) or "")
            name = str(it.get(name_key) or "")
            if not vid or not name:
                continue
            user = it.get("user") or {}
            remark = ""
            if tag_key and it.get(tag_key) is not None:
                remark = str(it.get(tag_key))
            elif isinstance(user, dict) and user.get("fanCount") is not None:
                remark = "播放：%s" % user.get("fanCount")
            items.append({"vod_id": vid, "vod_name": name,
                          "vod_pic": str(it.get(pic_key) or ""), "vod_remarks": remark})
        return items

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        root = self._json("/rest/pc-direct/page/queryNavigators")
        classes = []
        for it in (root.get("data") or []):
            cid = str(it.get("cid") or "")
            name = str(it.get("navName") or "")
            if cid and name:
                classes.append({"type_id": cid, "type_name": name})
        return {"class": classes}

    def homeVideoContent(self):
        root = self._json("/rest/pc-direct/rank/channel?channelId=&subChannelId=&rankLimit=30&rankPeriod=DAY")
        return {"list": self._cards(root.get("rankList"), "dougaId", "contentTitle", "coverUrl")}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        n = max(1, int(str(pg or 1)))
        root = self._json("/rest/pc-direct/channel/resource/query/match",
                          {"sortField": "rankScore", "channelId": str(tid), "page": str(n)})
        if int(root.get("result") or 0) != 0:
            raise RuntimeError("接口返回 result=%s %s" % (root.get("result"), root.get("error_msg") or ""))
        items = self._cards(root.get("feed"), "dougaId", "title", "coverUrl")
        # 该接口不返回总页数：有数据就允许继续翻页
        return {"list": items, "page": n, "pagecount": n if not items else n + 1,
                "limit": len(items) or 20}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        # jar 里 ACFun.searchContent 直接返回空列表，站点搜索走的是另一套签名接口
        return {"list": [], "page": 1, "pagecount": 1, "limit": 0}

    # ---------- 详情 ----------
    @staticmethod
    def _video_info(html):
        idx = html.find("window.videoInfo")
        if idx < 0:
            return {}
        start = html.find("{", idx)
        if start < 0:
            return {}
        depth = 0
        in_str = False
        i = start + 1
        depth = 1
        while i < len(html):
            ch = html[i]
            if in_str:
                if ch == "\\":
                    i += 2
                    continue
                if ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(html[start:i + 1])
                    except Exception:
                        return {}
            i += 1
        return {}

    def detailContent(self, ids):
        result = []
        for vid in (ids or []):
            aid = str(vid or "").strip()
            if not aid:
                continue
            try:
                html = self._req("/v/ac" + quote(aid))
            except Exception as exc:
                result.append({"vod_id": aid, "vod_name": "加载失败", "vod_pic": DEFAULT_PIC,
                               "vod_remarks": str(exc), "vod_play_from": "", "vod_play_url": ""})
                continue
            info = self._video_info(html)
            if not info:
                result.append({"vod_id": aid, "vod_name": aid, "vod_pic": DEFAULT_PIC,
                               "vod_remarks": "未取到 videoInfo", "vod_play_from": "", "vod_play_url": ""})
                continue
            user = info.get("user") or {}
            channel = info.get("channel") or {}
            year = ""
            try:
                ts = int(info.get("createTimeMillis") or 0)
                if ts > 0:
                    year = time.strftime("%Y", time.localtime(ts / 1000.0))
            except Exception:
                year = ""
            title = str(info.get("title") or aid)
            cur = str(info.get("currentVideoId") or "")
            desc = info.get("description")
            vod = {
                "vod_id": aid,
                "vod_name": title,
                "vod_pic": str(info.get("coverUrl") or DEFAULT_PIC) or DEFAULT_PIC,
                "vod_year": year,
                "vod_area": str(user.get("ipLocation") or ""),
                "vod_actor": str(user.get("name") or ""),
                "vod_director": "",
                "vod_content": "" if desc is None else str(desc),
                "type_name": str(channel.get("name") or ""),
                "vod_remarks": "",
                "vod_play_from": "ACFun" if cur else "",
                "vod_play_url": ("%s$%s|%s" % (title, aid, cur)) if cur else "",
            }
            if not vod["vod_play_url"]:
                vod["vod_remarks"] = "无播放源"
            result.append(vod)
        return {"list": result}

    # ---------- 播放 ----------
    QUALITY = ("1080p", "720p", "540p", "480p", "360p", "270p")

    def playerContent(self, flag, id, vipFlags):
        val = str(id or "").strip()
        parts = val.split("|")
        aid = parts[0]
        if not aid:
            return {"parse": 0, "msg": "播放 id 为空"}
        try:
            root = self._json("/rest/pc-direct/play/playInfo/ksPlayJson",
                              {"resourceId": aid, "resourceType": "2"})
        except Exception as exc:
            return {"parse": 0, "msg": "解析失败: %s" % exc}
        if int(root.get("result") or 0) != 0:
            return {"parse": 0, "msg": "接口返回 result=%s" % root.get("result")}
        info = root.get("playInfo") or {}
        ks = info.get("ksPlayJson") or ""
        if not ks:
            return {"parse": 0, "msg": "接口未返回 ksPlayJson"}
        try:
            play = json.loads(ks)
        except Exception:
            return {"parse": 0, "msg": "ksPlayJson 解析失败"}
        sets = play.get("adaptationSet") or []
        reps = (sets[0].get("representation") if sets else None) or []
        best = None
        for q in self.QUALITY:
            for r in reps:
                if str(r.get("qualityType") or "").lower() == q:
                    urls = r.get("backupUrl") or []
                    if urls:
                        best = urls[0]
                        break
            if best:
                break
        if not best:
            for r in reps:
                urls = r.get("backupUrl") or []
                if urls:
                    best = urls[0]
                    break
        if not best:
            return {"parse": 0, "msg": "未找到可播放地址"}
        return {"parse": 0, "url": best,
                "header": {"User-Agent": self.UA, "Referer": self.BASE + "/"}}
