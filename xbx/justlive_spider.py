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
    """JustLive 直播（live.yj1211.work），来源 jar/custom_spider.jar → com.github.catvod.spider.JustLive。

    init(extend) 可传入接口根地址覆盖默认 BASE（jar 的 init(context, str) 即为改 a）。
    """

    BASE = "http://live.yj1211.work"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
    HEADERS = {"User-Agent": UA}
    CLASSES = ["网游", "手游", "单机", "娱乐", "其他"]
    DEFAULT_AREA = {"网游": "英雄联盟", "手游": "王者荣耀", "单机": "主机游戏",
                    "娱乐": "聊天室", "其他": "生活分享"}
    FILTER_JSON = '''{"网游": [{"key": "class", "name": "类型", "value": [{"n": "英雄联盟", "v": "英雄联盟"}, {"n": "无畏契约", "v": "无畏契约"}, {"n": "CS:GO", "v": "CS:GO"}, {"n": "APEX英雄", "v": "APEX英雄"}, {"n": "永劫无间", "v": "永劫无间"}, {"n": "穿越火线", "v": "穿越火线"}, {"n": "命运方舟", "v": "命运方舟"}, {"n": "DOTA2", "v": "DOTA2"}, {"n": "吃鸡行动", "v": "吃鸡行动"}, {"n": "逃离塔科夫", "v": "逃离塔科夫"}, {"n": "传奇", "v": "传奇"}, {"n": "DNF", "v": "DNF"}, {"n": "卡拉彼丘", "v": "卡拉彼丘"}, {"n": "幕后高手", "v": "幕后高手"}, {"n": "生死狙击2", "v": "生死狙击2"}, {"n": "洛奇英雄传", "v": "洛奇英雄传"}, {"n": "最终幻想14", "v": "最终幻想14"}, {"n": "重生边缘", "v": "重生边缘"}, {"n": "星际战甲", "v": "星际战甲"}, {"n": "梦三国", "v": "梦三国"}, {"n": "英魂之刃", "v": "英魂之刃"}, {"n": "剑网3", "v": "剑网3"}]}], "手游": [{"key": "class", "name": "类型", "value": [{"n": "王者荣耀", "v": "王者荣耀"}, {"n": "和平精英", "v": "和平精英"}, {"n": "原神", "v": "原神"}, {"n": "崩坏：星穹铁道", "v": "崩坏：星穹铁道"}, {"n": "第五人格", "v": "第五人格"}, {"n": "LOL手游", "v": "LOL手游"}, {"n": "明日方舟", "v": "明日方舟"}, {"n": "黎明觉醒：生机", "v": "黎明觉醒：生机"}, {"n": "蛋仔派对", "v": "蛋仔派对"}, {"n": "冒险岛手游", "v": "冒险岛手游"}, {"n": "闪耀！优俊少女", "v": "闪耀！优俊少女"}, {"n": "斯露德", "v": "斯露德"}, {"n": "千年之旅", "v": "千年之旅"}, {"n": "白夜极光", "v": "白夜极光"}, {"n": "逆水寒手游", "v": "逆水寒手游"}, {"n": "率土之滨", "v": "率土之滨"}, {"n": "月圆之夜", "v": "月圆之夜"}]}], "单机": [{"key": "class", "name": "类型", "value": [{"n": "主机游戏", "v": "主机游戏"}, {"n": "我的世界", "v": "我的世界"}, {"n": "独立游戏", "v": "独立游戏"}, {"n": "怀旧游戏", "v": "怀旧游戏"}, {"n": "猛兽派对", "v": "猛兽派对"}, {"n": "星空", "v": "星空"}, {"n": "塞尔达传说", "v": "塞尔达传说"}, {"n": "苍翼：混沌效应", "v": "苍翼：混沌效应"}, {"n": "命运2", "v": "命运2"}, {"n": "收获日3", "v": "收获日3"}, {"n": "机战佣兵VI 境界天火", "v": "机战佣兵VI 境界天火"}, {"n": "暗黑破坏神Ⅳ", "v": "暗黑破坏神Ⅳ"}, {"n": "匹诺曹的谎言", "v": "匹诺曹的谎言"}, {"n": "博德之门3", "v": "博德之门3"}, {"n": "绝世好武功", "v": "绝世好武功"}, {"n": "恐怖游戏", "v": "恐怖游戏"}, {"n": "Dark and Darker", "v": "Dark and Darker"}, {"n": "Warlander", "v": "Warlander"}, {"n": "FORZA 极限竞速", "v": "FORZA 极限竞速"}, {"n": "边境", "v": "边境"}, {"n": "生化危机", "v": "生化危机"}]}], "娱乐": [{"key": "class", "name": "类型", "value": [{"n": "聊天室", "v": "聊天室"}, {"n": "视频唱见", "v": "视频唱见"}, {"n": "萌宅领域", "v": "萌宅领域"}, {"n": "视频聊天", "v": "视频聊天"}, {"n": "舞见", "v": "舞见"}, {"n": "唱见电台", "v": "唱见电台"}, {"n": "聊天电台", "v": "聊天电台"}, {"n": "甜宠电台", "v": "甜宠电台"}, {"n": "TopStar", "v": "TopStar"}, {"n": "虚拟Singer", "v": "虚拟Singer"}, {"n": "虚拟Gamer", "v": "虚拟Gamer"}, {"n": "虚拟声优", "v": "虚拟声优"}, {"n": "虚拟日常", "v": "虚拟日常"}, {"n": "星秀", "v": "星秀"}]}], "其他": [{"key": "class", "name": "类型", "value": [{"n": "生活分享", "v": "生活分享"}, {"n": "户外", "v": "户外"}, {"n": "日常", "v": "日常"}, {"n": "情感", "v": "情感"}, {"n": "运动", "v": "运动"}, {"n": "搞笑", "v": "搞笑"}, {"n": "手工绘画", "v": "手工绘画"}, {"n": "萌宠", "v": "萌宠"}, {"n": "美食", "v": "美食"}, {"n": "时尚", "v": "时尚"}, {"n": "社科法律心理", "v": "社科法律心理"}, {"n": "人文历史", "v": "人文历史"}, {"n": "校园学习", "v": "校园学习"}, {"n": "职场·技能", "v": "职场·技能"}, {"n": "科技", "v": "科技"}]}]}'''
    SEARCH_UID = "35717d71548f4ec9ab6f327cc16ad2bf"

    def __init__(self):
        self.net = None
        self.base = self.BASE

    def init(self, extend=None):
        ext = str(extend or "").strip()
        if ext:
            self.base = ext.rstrip("/")

    # ---------- 底层 ----------
    def _get_json(self, url):
        r = self.net.req(url, {"timeout": TIMEOUT, "headers": dict(self.HEADERS)})
        if r.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (r.get("error"), url))
        code = r.get("code") or 0
        c = r.get("content")
        if isinstance(c, (bytes, bytearray)):
            c = bytes(c).decode("utf-8", "replace")
        if code >= 400:
            raise RuntimeError("HTTP %s: %s" % (code, url))
        try:
            return json.loads(c or "{}")
        except Exception:
            raise RuntimeError("JSON 解析失败: %s" % url)

    # ---------- 首页 ----------
    def homeContent(self, filter=False):
        classes = [{"type_id": t, "type_name": t} for t in self.CLASSES]
        filters = json.loads(self.FILTER_JSON)
        data = self._get_json(self.base + "/api/live/getRecommend?page=1&size=20")
        items = []
        for it in (data.get("data") or []):
            if not isinstance(it, dict):
                continue
            pid = "platform=%s&roomId=%s" % (it.get("platForm"), it.get("roomId"))
            items.append({"vod_id": pid,
                          "vod_name": "%s%s" % (it.get("categoryName") or "",
                                                  it.get("roomName") or ""),
                          "vod_pic": it.get("roomPic") or "",
                          "vod_remarks": it.get("ownerName") or ""})
        return {"class": classes, "list": items, "filters": filters}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        ext = extend or {}
        cate = ext.get("cateId") or tid
        area = ext.get("class") or self.DEFAULT_AREA.get(str(cate), "")
        url = "%s/api/live/getRecommendByAreaAll?areaType=%s&area=%s&page=%s" % (
            self.base, quote(str(cate)), quote(str(area)), str(pg))
        data = self._get_json(url)
        items = []
        for it in (data.get("data") or []):
            if not isinstance(it, dict):
                continue
            pid = "platform=%s&roomId=%s" % (it.get("platForm"), it.get("roomId"))
            items.append({"vod_id": pid,
                          "vod_name": it.get("roomName") or "",
                          "vod_pic": it.get("roomPic") or "",
                          "vod_remarks": "%s-%s" % (it.get("ownerName") or "",
                                                     it.get("categoryName") or "")})
        return {"list": items, "page": int(str(pg)), "pagecount": int(str(pg)) + 1,
                "limit": len(items) or 20, "total": len(items)}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        result = []
        for vid in ids:
            vid = str(vid)
            info = self._get_json(self.base + "/api/live/getRoomInfo?" + vid).get("data") or {}
            real = self._get_json(self.base + "/api/live/getRealUrlMultiSource?" + vid).get("data") or {}
            keys = [k for k in real.keys() if str(k).startswith("线路")]
            keys.sort(key=lambda s: [int(x) if x.isdigit() else x
                                     for x in re.split(r"(\d+)", str(s))])
            froms, urls = [], []
            for k in keys:
                eps = []
                for ep in (real.get(k) or []):
                    if not isinstance(ep, dict):
                        continue
                    eps.append("%s$%s" % (ep.get("qualityName") or "", ep.get("playUrl") or ""))
                if eps:
                    froms.append(str(k))
                    urls.append("#".join(eps))
            platform = str(info.get("platForm") or "")
            for a, b in (("douyu", "斗鱼"), ("huya", "虎牙"), ("bilibili", "哔哩哔哩"),
                         ("douyin", "抖音"), ("cc", "网易CC")):
                platform = platform.replace(a, b)
            result.append({
                "vod_id": vid,
                "vod_name": info.get("roomName") or "",
                "vod_pic": info.get("roomPic") or "",
                "vod_area": platform,
                "vod_actor": info.get("ownerName") or "",
                "vod_remarks": "在线%s人" % info.get("online", ""),
                "vod_content": self.base + "/api/live/getRealUrlMultiSource?" + vid,
                "vod_director": "Qile",
                "type_name": info.get("categoryName") or "",
                "vod_play_from": "$$$".join(froms),
                "vod_play_url": "$$$".join(urls),
            })
        return {"list": result}

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        return {"parse": 0, "url": str(id or ""), "header": json.dumps(self.HEADERS),
                "jx": "", "playUrl": ""}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        url = "%s/api/live/search?platform=all&keyWords=%s&uid=%s" % (
            self.base, quote(str(key or "")), self.SEARCH_UID)
        data = self._get_json(url)
        items = []
        for it in (data.get("data") or []):
            if not isinstance(it, dict):
                continue
            pid = "platform=%s&roomId=%s" % (it.get("platform"), it.get("roomId"))
            items.append({"vod_id": pid,
                          "vod_name": it.get("nickName") or "",
                          "vod_pic": it.get("headPic") or "",
                          "vod_remarks": "直播中" if str(it.get("isLive")) == "1" else "未开播"})
        return {"list": items, "page": 1, "pagecount": 1, "limit": len(items) or 20,
                "total": len(items)}
