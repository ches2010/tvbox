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
    """360影视（SP360）— 360kan.com，纯 JSON API 爬虫。

    来源：jar/XYQ.jar → com.github.catvod.spider.SP360。
    categoryContent/homeContent/homeVideoContent/searchContent/playerContent 反编译完整；
    detailContent 原方法 jadx 未还原，用 --show-bad-code 捞回后按 bad-code 逻辑重写。

    - 站点：api.web.360kan.com（filter/list、rank、detail）、api.so.360kan.com（搜索）；
    - 请求头（m129）：Chrome/111 Linux UA + Referer https://www.360kan.com/ + 一组 sec-ch-ua/sec-fetch；
    - homeContent：内置 classes（电影1/电视剧2/综艺3/动漫4）+ filter（cat/year/area/rank）；
    - categoryContent：GET /v1/filter/list?catid=<tid>&pageno=<pg>，extend 逐项 &key=URLEncode(value)；
      data.movies[] → vod_id=<tid>_<id>、vod_name=title、vod_pic='https:'+cover（cover 已含 http 时不重复拼）、
      vod_remarks=upinfo（实际 API 多无此字段，回落空）；pagecount=ceil(total/24)、limit=24；
    - homeVideoContent：GET /v1/rank?cat=1 → data[]，vod_id=<cat>_<ent_id>；
    - searchContent：GET https://api.so.360kan.com/index?force_v=1&kw=<kw>&from=&pageno=1&v_ap=1&tab=all，
      data.longData.rows[] → vod_id=<cat_id>_<en_id>、vod_name=titleTxt、vod_pic=cover、vod_remarks=score；
    - detailContent：GET /v1/detail?cat=<split0>&id=<split1> →
      title/cdncover/moviecategory//pubdate/area//doubanscore/actor//director//description；
      vod_play_from=playlink_sites($$$)；播放：有 defaultepisode → period+' '+name$<url 去查询串>（# 连接）；
      否则按 playlink_sites 取 playlinksdetail[site].default_url（sort$<url>，$$$ 连接）；
    - playerContent：parse=1、jx=1、url=播放值（交 App 的 jx 解析器）。
    """

    FILTER_BASE = "https://api.web.360kan.com/v1/filter/list?catid="
    RANK_URL = "https://api.web.360kan.com/v1/rank?cat=1"
    DETAIL_URL = "https://api.web.360kan.com/v1/detail"
    SEARCH_URL = "https://api.so.360kan.com/index?force_v=1&kw=%s&from=&pageno=1&v_ap=1&tab=all"
    UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/111.0.0.0 Safari/537.36"
    REFERRER = "https://www.360kan.com/"
    CLASS_FILTERS = {'classes': [{'type_name': '电影', 'type_id': '1'}, {'type_name': '电视剧', 'type_id': '2'}, {'type_name': '综艺', 'type_id': '3'}, {'type_name': '动漫', 'type_id': '4'}], 'filter': {'1': [{'key': 'cat', 'name': '类型', 'value': [{'n': '全部', 'v': ''}, {'n': '喜剧', 'v': '喜剧'}, {'n': '爱情', 'v': '爱情'}, {'n': '动作', 'v': '动作'}, {'n': '恐怖', 'v': '恐怖'}, {'n': '科幻', 'v': '科幻'}, {'n': '剧情', 'v': '剧情'}, {'n': '犯罪', 'v': '犯罪'}, {'n': '奇幻', 'v': '奇幻'}, {'n': '战争', 'v': '战争'}, {'n': '悬疑', 'v': '悬疑'}, {'n': '动画', 'v': '动画'}, {'n': '文艺', 'v': '文艺'}, {'n': '纪录', 'v': '纪录'}, {'n': '传记', 'v': '传记'}, {'n': '歌舞', 'v': '歌舞'}, {'n': '古装', 'v': '古装'}, {'n': '历史', 'v': '历史'}, {'n': '惊悚', 'v': '惊悚'}, {'n': '伦理', 'v': '伦理'}, {'n': '其他', 'v': '其他'}]}, {'key': 'year', 'name': '年代', 'value': [{'n': '全部', 'v': ''}, {'n': '2023', 'v': '2023'}, {'n': '2022', 'v': '2022'}, {'n': '2021', 'v': '2021'}, {'n': '2020', 'v': '2020'}, {'n': '2019', 'v': '2019'}, {'n': '2018', 'v': '2018'}, {'n': '2017', 'v': '2017'}, {'n': '2016', 'v': '2016'}, {'n': '2015', 'v': '2015'}, {'n': '2014', 'v': '2014'}, {'n': '2013', 'v': '2013'}, {'n': '2012', 'v': '2012'}, {'n': '2010', 'v': '2010'}, {'n': '2009', 'v': '2009'}, {'n': '2008', 'v': '2008'}, {'n': '2007', 'v': '2007'}, {'n': '更早', 'v': 'lt_year'}]}, {'key': 'area', 'name': '地区', 'value': [{'n': '全部', 'v': ''}, {'n': '内地', 'v': '大陆'}, {'n': '中国香港', 'v': '香港'}, {'n': '中国台湾', 'v': '台湾'}, {'n': '泰国', 'v': '泰国'}, {'n': '美国', 'v': '美国'}, {'n': '韩国', 'v': '韩国'}, {'n': '日本', 'v': '日本'}, {'n': '法国', 'v': '法国'}, {'n': '英国', 'v': '英国'}, {'n': '德国', 'v': '德国'}, {'n': '印度', 'v': '印度'}, {'n': '其他', 'v': '其他'}]}, {'key': 'rank', 'name': '排序', 'value': [{'n': '最近热映', 'v': 'rankhot'}, {'n': '最近上映', 'v': 'ranklatest'}, {'n': '最受好评', 'v': 'rankpoint'}]}], '2': [{'key': 'cat', 'name': '类型', 'value': [{'n': '全部', 'v': ''}, {'n': '言情', 'v': '言情'}, {'n': '剧情', 'v': '剧情'}, {'n': '伦理', 'v': '伦理'}, {'n': '喜剧', 'v': '喜剧'}, {'n': '悬疑', 'v': '悬疑'}, {'n': '都市', 'v': '都市'}, {'n': '偶像', 'v': '偶像'}, {'n': '古装', 'v': '古装'}, {'n': '军事', 'v': '军事'}, {'n': '警匪', 'v': '警匪'}, {'n': '历史', 'v': '历史'}, {'n': '励志', 'v': '励志'}, {'n': '神话', 'v': '神话'}, {'n': '谍战', 'v': '谍战'}, {'n': '青春', 'v': '青春剧'}, {'n': '家庭', 'v': '家庭剧'}, {'n': '动作', 'v': '动作'}, {'n': '情景', 'v': '情景'}, {'n': '武侠', 'v': '武侠'}, {'n': '科幻', 'v': '科幻'}, {'n': '其他', 'v': '其他'}, {'n': '全部', 'v': ''}]}, {'key': 'year', 'name': '年代', 'value': [{'n': '全部', 'v': ''}, {'n': '2023', 'v': '2023'}, {'n': '2022', 'v': '2022'}, {'n': '2021', 'v': '2021'}, {'n': '2020', 'v': '2020'}, {'n': '2019', 'v': '2019'}, {'n': '2018', 'v': '2018'}, {'n': '2017', 'v': '2017'}, {'n': '2016', 'v': '2016'}, {'n': '2015', 'v': '2015'}, {'n': '2014', 'v': '2014'}, {'n': '2013', 'v': '2013'}, {'n': '2012', 'v': '2012'}, {'n': '2010', 'v': '2010'}, {'n': '2009', 'v': '2009'}, {'n': '2008', 'v': '2008'}, {'n': '2007', 'v': '2007'}, {'n': '更早', 'v': 'lt_year'}]}, {'key': 'area', 'name': '地区', 'value': [{'n': '全部', 'v': ''}, {'n': '内地', 'v': '内地'}, {'n': '中国香港', 'v': '香港'}, {'n': '中国台湾', 'v': '台湾'}, {'n': '泰国', 'v': '泰国'}, {'n': '日本', 'v': '日本'}, {'n': '韩国', 'v': '韩国'}, {'n': '美国', 'v': '美国'}, {'n': '英国', 'v': '英国'}, {'n': '新加坡', 'v': '新加坡'}]}, {'key': 'rank', 'name': '排序', 'value': [{'n': '最近热映', 'v': 'rankhot'}, {'n': '最近上映', 'v': 'ranklatest'}, {'n': '最受好评', 'v': 'rankpoint'}]}], '3': [{'key': 'cat', 'name': '类型', 'value': [{'n': '全部', 'v': ''}, {'n': '脱口秀', 'v': '脱口秀'}, {'n': '真人秀', 'v': '真人秀'}, {'n': '搞笑', 'v': '搞笑'}, {'n': '选秀', 'v': '选秀'}, {'n': '八卦', 'v': '八卦'}, {'n': '访谈', 'v': '访谈'}, {'n': '情感', 'v': '情感'}, {'n': '生活', 'v': '生活'}, {'n': '晚会', 'v': '晚会'}, {'n': '音乐', 'v': '音乐'}, {'n': '职场', 'v': '职场'}, {'n': '美食', 'v': '美食'}, {'n': '时尚', 'v': '时尚'}, {'n': '游戏', 'v': '游戏'}, {'n': '少儿', 'v': '少儿'}, {'n': '体育', 'v': '体育'}, {'n': '纪实', 'v': '纪实'}, {'n': '科教', 'v': '科教'}, {'n': '曲艺', 'v': '曲艺'}, {'n': '歌舞', 'v': '歌舞'}, {'n': '财经', 'v': '财经'}, {'n': '汽车', 'v': '汽车'}, {'n': '播报', 'v': '播报'}, {'n': '其他', 'v': '其他'}]}, {'key': 'area', 'name': '地区', 'value': [{'n': '全部', 'v': ''}, {'n': '内地', 'v': '大陆'}, {'n': '中国香港', 'v': '香港'}, {'n': '中国台湾', 'v': '台湾'}, {'n': '日本', 'v': '日本'}, {'n': '欧美', 'v': '欧美'}]}, {'key': 'rank', 'name': '排序', 'value': [{'n': '最近热映', 'v': 'rankhot'}, {'n': '最近上映', 'v': 'ranklatest'}]}], '4': [{'key': 'cat', 'name': '类型', 'value': [{'n': '全部', 'v': ''}, {'n': '热血', 'v': '热血'}, {'n': '科幻', 'v': '科幻'}, {'n': '美少女', 'v': '美少女'}, {'n': '魔幻', 'v': '魔幻'}, {'n': '经典', 'v': '经典'}, {'n': '励志', 'v': '励志'}, {'n': '少儿', 'v': '少儿'}, {'n': '冒险', 'v': '冒险'}, {'n': '搞笑', 'v': '搞笑'}, {'n': '推理', 'v': '推理'}, {'n': '恋爱', 'v': '恋爱'}, {'n': '治愈', 'v': '治愈'}, {'n': '幻想', 'v': '幻想'}, {'n': '校园', 'v': '校园'}, {'n': '动物', 'v': '动物'}, {'n': '机战', 'v': '机战'}, {'n': '亲子', 'v': '亲子'}, {'n': '儿歌', 'v': '儿歌'}, {'n': '运动', 'v': '运动'}, {'n': '悬疑', 'v': '悬疑'}, {'n': '怪物', 'v': '怪物'}, {'n': '战争', 'v': '战争'}, {'n': '益智', 'v': '益智'}, {'n': '青春', 'v': '青春'}, {'n': '童话', 'v': '童话'}, {'n': '竞技', 'v': '竞技'}, {'n': '动作', 'v': '动作'}, {'n': '社会', 'v': '社会'}, {'n': '友情', 'v': '友情'}, {'n': '真人版', 'v': '真人版'}, {'n': '电影版', 'v': '电影版'}, {'n': 'OVA版', 'v': 'OVA版'}, {'n': 'TV版', 'v': 'TV版'}, {'n': '新番动画', 'v': '新番动画'}, {'n': '完结动画', 'v': '完结动画'}]}, {'key': 'year', 'name': '年代', 'value': [{'n': '全部', 'v': ''}, {'n': '2023', 'v': '2023'}, {'n': '2022', 'v': '2022'}, {'n': '2021', 'v': '2021'}, {'n': '2020', 'v': '2020'}, {'n': '2019', 'v': '2019'}, {'n': '2018', 'v': '2018'}, {'n': '2017', 'v': '2017'}, {'n': '2016', 'v': '2016'}, {'n': '2015', 'v': '2015'}, {'n': '2014', 'v': '2014'}, {'n': '2013', 'v': '2013'}, {'n': '2012', 'v': '2012'}, {'n': '2011', 'v': '2011'}, {'n': '2010', 'v': '2010'}, {'n': '2009', 'v': '2009'}, {'n': '2008', 'v': '2008'}, {'n': '2007', 'v': '2007'}, {'n': '2006', 'v': '2006'}, {'n': '2005', 'v': '2005'}, {'n': '2004', 'v': '2004'}, {'n': '更早', 'v': '更早'}]}, {'key': 'area', 'name': '地区', 'value': [{'n': '全部', 'v': ''}, {'n': '内地', 'v': '大陆'}, {'n': '日本', 'v': '日本'}, {'n': '美国', 'v': '美国'}]}, {'key': 'rank', 'name': '排序', 'value': [{'n': '最近热映', 'v': 'rankhot'}, {'n': '最近上映', 'v': 'ranklatest'}]}]}}

    def __init__(self):
        self.net = None

    def init(self, extend=""):
        pass

    def _headers(self):
        return {
            "user-agent": self.UA,
            "referer": self.REFERRER,
            "sec-ch-ua": '"Chromium";v="111", "Not(A:Brand";v="8"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"Linux"',
            "sec-fetch-site": "cross-site",
            "sec-fetch-mode": "navigate",
            "sec-fetch-user": "?1",
            "sec-fetch-dest": "document",
        }

    def _get_json(self, url):
        resp = self.net.req(url, {"timeout": TIMEOUT, "headers": self._headers()})
        if resp.get("error"):
            raise RuntimeError("请求失败: %s (%s)" % (resp["error"], url))
        if (resp.get("code") or 0) >= 400:
            raise RuntimeError("HTTP %s: %s" % (resp.get("code"), url))
        try:
            return json.loads(resp.get("content") or "")
        except Exception:
            raise RuntimeError("JSON 解析失败: %s" % url)

    @staticmethod
    def _cover(cover):
        cover = str(cover or "")
        if not cover:
            return ""
        return cover if cover.startswith("http") else "https:" + cover

    # ================= 入口：分类 =================
    def homeContent(self, filter):
        result = {"class": self.CLASS_FILTERS["classes"]}
        if filter:
            result["filters"] = self.CLASS_FILTERS["filter"]
        return result

    def categoryContent(self, tid, pg, filter, extend):
        n = int(str(pg or 1))
        url = "%s%s&pageno=%d" % (self.FILTER_BASE, tid, n)
        ex = extend if isinstance(extend, dict) else {}
        for k, v in ex.items():
            v = str(v).strip()
            if v:
                url += "&%s=%s" % (k, quote(v))
        data = self._get_json(url).get("data") or {}
        movies = data.get("movies") or []
        items = []
        for m in movies:
            if not isinstance(m, dict):
                continue
            items.append({"vod_id": "%s_%s" % (tid, m.get("id")),
                          "vod_name": str(m.get("title") or ""),
                          "vod_pic": self._cover(m.get("cover")),
                          "vod_remarks": str(m.get("upinfo") or "")})
        total = int(data.get("total") or 0)
        pagecount = total // 24 if total % 24 == 0 else total // 24 + 1
        return {"list": items, "page": int(data.get("current_page") or n),
                "pagecount": pagecount, "limit": 24, "total": total}

    # ================= 入口：首页推荐 =================
    def homeVideoContent(self):
        data = self._get_json(self.RANK_URL).get("data") or []
        items = []
        for it in data:
            if not isinstance(it, dict):
                continue
            items.append({"vod_id": "%s_%s" % (it.get("cat"), it.get("ent_id")),
                          "vod_name": str(it.get("title") or ""),
                          "vod_pic": self._cover(it.get("cover")),
                          "vod_remarks": str(it.get("upinfo") or "")})
        return {"list": items}

    # ================= 入口：搜索 =================
    def searchContent(self, key, quick, pg="1"):
        wd = str(key or "").strip()
        n = int(str(pg or 1))
        if not wd:
            return {"list": [], "page": n, "pagecount": n, "limit": 0}
        url = self.SEARCH_URL % quote(wd)
        data = (self._get_json(url).get("data") or {})
        # jar 期望 data.longData.rows；实际 API 已改为 data.video.dy（video 也可能直接是列表）
        long_data = data.get("longData") if isinstance(data.get("longData"), dict) else {}
        rows = long_data.get("rows") or []
        if not rows:
            video = data.get("video")
            if isinstance(video, list):
                rows = video
            elif isinstance(video, dict):
                for k in ("dy", "rows", "list", "data", "result"):
                    if isinstance(video.get(k), list):
                        rows = video[k]
                        break
        items = []
        for it in rows:
            if not isinstance(it, dict):
                continue
            # 详情接口用字符串 id（形如 fabmaBH3RHr4Sx），从 url 的 /m/xxx.html 提取；无则回落 id/en_id
            sid = ""
            mm = re.search(r"/m/([^/]+?)\.html", str(it.get("url") or ""))
            if mm:
                sid = mm.group(1)
            else:
                sid = str(it.get("id") or it.get("en_id") or "")
            items.append({"vod_id": "%s_%s" % (it.get("cat_id"), sid),
                          "vod_name": str(it.get("titleTxt") or it.get("title") or ""),
                          "vod_pic": self._cover(it.get("cover")),
                          "vod_remarks": str(it.get("year") or it.get("score") or "")})
        return self.page(items, n, 20)

    # ================= 入口：详情 =================
    @staticmethod
    def _strip_query(url):
        try:
            from urllib.parse import urlsplit
            sp = urlsplit(str(url))
            return "%s://%s%s" % (sp.scheme, sp.netloc, sp.path)
        except Exception:
            return str(url)

    def detailContent(self, ids):
        result = []
        for vid in ids:
            parts = str(vid).split("_")
            cat, mid = (parts[0] if parts else ""), (parts[1] if len(parts) > 1 else "")
            url = "%s?cat=%s&id=%s" % (self.DETAIL_URL, quote(cat), quote(mid))
            data = self._get_json(url).get("data") or {}
            vod = {
                "vod_id": "%s_%s" % (cat, data.get("ent_id") or mid),
                "vod_name": str(data.get("title") or ""),
                "vod_pic": self._cover(data.get("cdncover")),
                "type_name": "/".join(data.get("moviecategory") or []),
                "vod_year": str(data.get("pubdate") or ""),
                "vod_area": "/".join(data.get("area") or []),
                "vod_remarks": str(data.get("doubanscore") or ""),
                "vod_actor": "/".join(data.get("actor") or []),
                "vod_director": "/".join(data.get("director") or []),
                "vod_content": str(data.get("description") or ""),
                "vod_play_from": "$$$".join(data.get("playlink_sites") or []),
                "vod_play_url": "",
            }
            eps = data.get("defaultepisode")
            if isinstance(eps, list) and eps:
                parts2 = []
                for ep in eps:
                    if not isinstance(ep, dict):
                        continue
                    u = self._strip_query(ep.get("url"))
                    parts2.append("%s %s$%s" % (ep.get("period") or "", ep.get("name") or "", u))
                vod["vod_play_url"] = "#".join(parts2)
            else:
                sites = data.get("playlink_sites") or []
                details = data.get("playlinksdetail") if isinstance(data.get("playlinksdetail"), dict) else {}
                lines = []
                for site in sites:
                    d = details.get(site) if isinstance(details.get(site), dict) else {}
                    u = self._strip_query(d.get("default_url"))
                    if u:
                        lines.append("%s$%s" % (d.get("sort") or site, u))
                vod["vod_play_url"] = "$$$".join(lines)
            if not vod["vod_play_url"]:
                vod["msg"] = "未取到播放地址（detailContent 按 bad-code 还原）"
            result.append(vod)
        return {"list": result}

    # ================= 入口：播放 =================
    def playerContent(self, flag, id, vipFlags):
        return {"parse": 1, "url": str(id or ""), "jx": "1", "playUrl": ""}
