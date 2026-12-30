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
    """YJ1211 直播聚合（live.yj1211.work）。

    来源：jar/XYQ.jar → com.github.catvod.spider.Yj1211（--show-bad-code 反编译还原）。
    直播爬虫：聚合 推荐/斗鱼/哔哩哔哩/虎牙/网易CC/抖音 六平台的直播房间。

    - 站点 http://live.yj1211.work/api/live/：
      · getRecommend{tid}page={pg}&size=20        按平台/推荐取房间（tid 为分类后缀，推荐="?"）
      · getRecommendByAreaAll?areaType=&area=&page=  按区域取房间
      · getAllAreas                               区域筛选项
      · getRoomInfo?platform=&roomId=             房间详情
      · getRealUrl?platform=&roomId=              真实播放地址（按清晰度）
      · search?platform=all&keyWords=&isLive=0    搜索
    - vod_id 格式：platform&roomId
    - homeContent：class（6 平台）+ filters（区域）+ list（推荐前 10）
    - categoryContent：按平台/区域分页；选中单一区域时走 getRecommendByAreaAll
    - detailContent：getRoomInfo + getRealUrl，按清晰度字段生成播放地址
    - playerContent：直连播放 + 自定义 UA header
    - searchContent：搜索直播房间（nickName/headPic/cateName）
    站点沙箱内不可达（DNS 可解析但请求不通），需 App 实测；detailContent 清晰度字段映射
    按反编译还原，若播放异常可改 playerContent 的 parse 或微调 QUALITY。
    """

    BASE = "http://live.yj1211.work/api/live/"
    UA = ("Mozilla/5.0 (Windows NT 10.0; WOW64) AppleWebKit/537.36 (KHTML, like Gecko) "
          "Chrome/102.0.5005.134 YaBrowser/22.7.1.755 (beta) Yowser/2.5 Safari/537.36")
    PLATFORMS = [
        ("推荐", "?"),
        ("斗鱼", "ByPlatform?platform=douyu&"),
        ("哔哩哔哩", "ByPlatform?platform=bilibili&"),
        ("虎牙", "ByPlatform?platform=huya&"),
        ("网易CC", "ByPlatform?platform=cc&"),
        ("抖音", "ByPlatform?platform=douyin&"),
    ]
    # getRealUrl 返回的清晰度字段 → 显示名（按反编译清晰度表还原，字段名可能需 App 实测微调）
    QUALITY = {
        "OD": "原画", "原画": "原画",
        "SQ": "超清", "超清": "超清", "UHD": "超清",
        "HD": "高清", "高清": "高清",
        "QD": "清晣", "清晰": "清晣",
        "FD": "流畅", "流畅": "流畅", "LD": "流畅",
        "2K": "2K", "4K": "4K",
        "FHD": "全高清", "全高清": "全高清",
        "JS": "极速", "极速": "极速",
        "普音": "普通音质", "普通音质": "普通音质",
        "高音": "高音质", "高音质": "高音质",
    }

    def __init__(self):
        self.net = None

    def init(self, extend=None):
        pass

    def _headers(self):
        return {"User-Agent": self.UA}

    def _req_text(self, url):
        last = ""
        for _ in range(3):  # 与 jar 一致：最多重试 3 次
            try:
                r = self.net.req(url, {"timeout": TIMEOUT, "headers": self._headers()})
                if r.get("error"):
                    last = str(r.get("error"))
                    continue
                code = r.get("code") or 0
                c = r.get("content")
                if c is None:
                    continue
                if isinstance(c, (bytes, bytearray)):
                    c = bytes(c).decode("utf-8", "replace")
                if code >= 400:
                    last = "HTTP %s" % code
                    continue
                return c
            except Exception as e:
                last = str(e)
        raise RuntimeError("请求失败(%s): %s" % (last, url))

    def _get_json(self, url):
        try:
            return json.loads(self._req_text(url) or "{}")
        except Exception:
            raise RuntimeError("JSON 解析失败: %s" % url)

    @staticmethod
    def _room_item(it):
        return {
            "vod_id": "%s&%s" % (it.get("platForm") or it.get("platform") or "", it.get("roomId") or ""),
            "vod_name": str(it.get("ownerName") or it.get("nickName") or ""),
            "vod_pic": str(it.get("roomPic") or it.get("headPic") or ""),
            "vod_remarks": str(it.get("categoryName") or it.get("cateName") or ""),
        }

    def homeContent(self, filter):
        result = {"class": [{"type_name": n, "type_id": t} for n, t in self.PLATFORMS]}
        if filter:
            filters = {}
            try:
                areas = self._get_json(self.BASE + "getAllAreas").get("data") or []
                area_filters = []
                for gi, group in enumerate(areas):
                    if not isinstance(group, list) or not group:
                        continue
                    gname = str(group[0].get("typeName", "") or "")
                    vals = [{"n": "全部", "v": gname + "=all"}]
                    for it in group:
                        an = str(it.get("areaName", "") or "")
                        if an:
                            vals.append({"n": an, "v": gname + "=" + an})
                    area_filters.append({"key": "typeName%d" % gi, "name": gname, "value": vals})
                for n, t in self.PLATFORMS:
                    filters[t] = area_filters
            except Exception:
                pass
            if filters:
                result["filters"] = filters
        try:
            data = self._get_json(self.BASE + "getRecommend?page=1&size=20").get("data") or []
            result["list"] = [self._room_item(it) for it in data[:10] if isinstance(it, dict)]
        except Exception:
            result["list"] = []
        return result

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        ex = extend if isinstance(extend, dict) else {}
        sel = []
        for k, v in ex.items():
            if str(k).startswith("typeName") and v and "=" in str(v):
                gt, area = str(v).split("=", 1)
                if area and area != "all":
                    sel.append((gt, area))
        if len(sel) == 1:
            gt, area = sel[0]
            url = self.BASE + "getRecommendByAreaAll?areaType=%s&area=%s&page=%d" % (quote(gt), quote(area), pg)
        else:
            url = self.BASE + "getRecommend%spage=%d&size=20" % (tid, pg)
        data = self._get_json(url).get("data") or []
        items = [self._room_item(it) for it in data if isinstance(it, dict)]
        return {"list": items, "page": pg, "pagecount": pg, "limit": len(items) or 20, "total": len(items)}

    def detailContent(self, ids):
        result = []
        for vid in ids:
            parts = str(vid).split("&")
            platform = parts[0] if parts else ""
            room_id = parts[1] if len(parts) > 1 else ""
            info = self._get_json(self.BASE + "getRoomInfo?platform=%s&roomId=%s" % (
                quote(platform), quote(room_id))).get("data") or {}
            streams = self._get_json(self.BASE + "getRealUrl?platform=%s&roomId=%s" % (
                quote(platform), quote(room_id))).get("data")
            play = []
            if isinstance(streams, dict):
                for code, u in streams.items():
                    if isinstance(u, str) and u.startswith("http"):
                        play.append("%s$%s" % (self.QUALITY.get(str(code), str(code)), u))
            elif isinstance(streams, list):
                for u in streams:
                    if isinstance(u, str) and u.startswith("http"):
                        play.append(u)
            play_url = "#".join(play) if play else "NoStream$nolink"
            live = str(info.get("isLive", "") or "")
            result.append({
                "vod_id": vid,
                "vod_pic": str(info.get("roomPic") or ""),
                "vod_name": str(info.get("roomName") or ""),
                "vod_area": str(info.get("platForm") or platform),
                "type_name": "录播" if live == "" else "正在直播中",
                "vod_actor": "观看人数:%s" % (info.get("online") or ""),
                "vod_director": "%s RoomID:%s" % (info.get("ownerName") or "", room_id),
                "vod_content": str(info.get("categoryName") or ""),
                "vod_play_from": "YJ1211",
                "vod_play_url": play_url,
            })
        return {"list": result}

    def playerContent(self, flag, id, vipFlags):
        # getRealUrl 已返回真实流地址，直连播放并带 UA header
        return {"parse": 0, "url": str(id or ""), "header": self._headers(), "jx": "", "playUrl": ""}

    def searchContent(self, key, quick, pg="1"):
        wd = str(key or "").strip()
        n = int(str(pg or 1))
        if not wd:
            return {"list": [], "page": n, "pagecount": n, "limit": 0}
        url = self.BASE + "search?platform=all&keyWords=%s&isLive=0" % quote(wd)
        data = self._get_json(url).get("data") or []
        items = []
        for it in data[:20]:
            if not isinstance(it, dict):
                continue
            items.append({
                "vod_id": "%s&%s" % (it.get("platform") or "", it.get("roomId") or ""),
                "vod_name": str(it.get("nickName") or ""),
                "vod_pic": str(it.get("headPic") or ""),
                "vod_remarks": str(it.get("cateName") or ""),
            })
        return self.page(items, n, 20)
