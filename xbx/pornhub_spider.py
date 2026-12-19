"""TVBox 站点源（Python）— cn.pornhub.com / Pornhub 中文版。

站点地图：见 tmp/recon_pornhub.json
反爬要点：
  - 页面请求无需特殊 cookie，新会话直接 200；
  - 播放 m3u8 必须带 Referer: https://cn.pornhub.com/，否则 CDN 返回 412；
  - 播放 URL 含签名和过期时间，必须实时抓详情页获取，不能缓存。
"""
import json
import re
from urllib.parse import quote, urljoin

from base.spider import Spider as BaseSpider

TIMEOUT = 20000

SORTS = [
    ("", "推荐"),
    ("ht", "最热门"),
    ("mv", "最多观看"),
    ("tr", "最高评分"),
    ("cm", "最新"),
]

CATEGORIES = [
    ("categories/teen", "18-25岁"),
    ("categories/hentai", "色情日漫"),
    ("categories/college", "大学"),
    ("categories/pornstar", "色情明星"),
    ("categories/babe", "风情少女"),
    ("gay", "男同"),
    ("transgender", "跨性别"),
]

QUALITY_ORDER = ["2160", "1080", "720", "480", "240", "essential"]


class Spider(BaseSpider):
    # 分类 tid 格式："video" | "video_ht" | "categories/teen" | "gay" ...
    LIST_TPL = "{path}?page={pg}"

    def init(self, extend=""):
        opt = {}
        try:
            opt = json.loads(extend) if extend else {}
        except Exception:
            pass
        self.site = str(opt.get("site_url") or "https://cn.pornhub.com").rstrip("/")
        self.play_referer = self.site + "/"
        self.ua = str(self.net.getUserAgent() or "")

    # ---------- glue ----------
    def _get(self, url):
        content = ""
        last_code = 0
        for attempt in range(2):
            resp = self.net.req(url, {
                "timeout": TIMEOUT,
                "headers": {
                    "User-Agent": self.ua,
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "zh-CN,zh;q=0.9",
                },
            })
            if resp.get("error"):
                raise RuntimeError("请求失败: %s" % resp["error"])
            code = resp.get("code") or 0
            last_code = code
            content = resp.get("content") or ""
            if code == 200 and isinstance(content, str) and len(content) >= 3000:
                return content
            if attempt == 0:
                self.net.sleep(1500)
        raise RuntimeError("HTTP %s 响应异常(疑似限流): %s" % (last_code, url))

    def _abs(self, url):
        url = str(url or "")
        if re.match(r"^https?://", url):
            return url
        return urljoin(self.site + "/", url)

    @staticmethod
    def _clean(text):
        return re.sub(r"\s+", " ", str(text or "")).strip()

    @staticmethod
    def _play_line(episodes):
        parts = []
        for name, value in episodes:
            name = re.sub(r"[$#]", "", str(name)).strip()
            parts.append("%s$%s" % (name or "正片", value))
        return "#".join(parts)

    @staticmethod
    def _card(vid, name, pic="", remarks=""):
        return {"vod_id": vid, "vod_name": name, "vod_pic": pic, "vod_remarks": remarks}

    # ---------- parsing ----------
    def _parse_list(self, html):
        items = []
        seen = set()
        for block in re.findall(r'<li[^>]*class="[^"]*pcVideoListItem[^"]*"[^>]*>(.*?)</li>', html, re.S):
            m = re.search(r'href="(/view_video\.php\?viewkey=([0-9a-zA-Z]+)[^"]*)"', block)
            if not m:
                continue
            vkey = m.group(2)
            if vkey in seen:
                continue
            seen.add(vkey)
            title = re.search(r'title="([^"]*)"', block)
            name = self._clean(title.group(1) if title else "")
            if not name:
                t = re.search(r'<a[^>]+href="%s"[^>]*>([^<]+)</a>' % re.escape(m.group(1)), block)
                name = self._clean(t.group(1) if t else "")
            img = re.search(r'data-image="(https?://[^"]+)"', block) or re.search(r'src="(https?://[^"]+)"', block)
            dur = re.search(r'class="duration">([^<]*)<', block)
            items.append(self._card(vkey, name or vkey, img.group(1) if img else "",
                                    self._clean(dur.group(1)) if dur else ""))
        return items

    def _pagecount(self, html):
        nums = [int(x) for x in re.findall(r'<li[^>]*class="page_number"[^>]*>\s*<a[^>]*>\s*(\d+)\s*</a>', html)]
        return max(nums) if nums else 1

    def _detail_vod(self, vid, html):
        def meta(prop, fallback=""):
            m = re.search(r'<meta[^>]+(?:property|name)="%s"[^>]+content="([^"]*)"' % prop, html)
            return m.group(1) if m else fallback

        name = self._clean(meta("og:title")) or vid
        pic = meta("og:image")
        content = self._clean(meta("og:description"))
        views = re.search(r'class="count">([^<]+)<', html)
        performer = re.search(r'href="(?:https?://[^"]*cn\.pornhub\.com)?/(?:pornstar|model|channels)/[^"]+"[^>]*>([^<]{1,60})<', html)
        tags = []
        for _, tag in re.findall(r'href="(?:https?://[^"]*cn\.pornhub\.com)?(/categories/[^"]+)"[^>]*>\s*([^<]{1,40})<', html):
            tag = self._clean(tag)
            if tag and tag not in tags:
                tags.append(tag)
        episodes = [("正片", vid)]
        return {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic,
            "vod_remarks": views.group(1).strip() if views else "",
            "vod_year": "",
            "vod_area": "",
            "vod_actor": self._clean(performer.group(1)) if performer else "",
            "vod_director": "",
            "vod_content": content,
            "type_name": " / ".join(tags[:5]),
            "vod_play_from": "Pornhub",
            "vod_play_url": self._play_line(episodes),
        }

    # ---------- entries ----------
    def homeContent(self, filter):
        classes = [{"type_id": "video", "type_name": "推荐"}]
        for sort, name in SORTS[1:]:
            classes.append({"type_id": "video_%s" % sort, "type_name": name})
        for path, name in CATEGORIES:
            classes.append({"type_id": path, "type_name": name})
        return {"class": classes}

    def categoryContent(self, tid, pg, filter, extend):
        n = int(str(pg or 1))
        if tid.startswith("video_"):
            sort = tid.split("_", 1)[1]
            url = "%s/video?o=%s&page=%d" % (self.site, sort, n) if n > 1 else "%s/video?o=%s" % (self.site, sort)
        elif tid == "video":
            url = "%s/video?page=%d" % (self.site, n) if n > 1 else "%s/video" % self.site
        else:
            sep = "&" if "?" in tid else "?"
            url = "%s/%s%s" % (self.site, tid, "%spage=%d" % (sep, n) if n > 1 else "")
        html = self._get(url)
        items = self._parse_list(html)
        pagecount = self._pagecount(html)
        return {"list": items, "page": n, "pagecount": pagecount, "limit": len(items)}

    def homeVideoContent(self):
        html = self._get(self.site + "/video")
        return {"list": self._parse_list(html)[:24]}

    def searchContent(self, key, quick, pg):
        return self._search(key, pg)

    def searchContentPage(self, key, quick, pg):
        return self._search(key, pg)

    def _search(self, key, pg):
        n = int(str(pg or 1))
        kw = self._clean(key)
        if not kw:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0}
        url = "%s/video/search?search=%s&page=%d" % (self.site, quote(kw), n)
        try:
            html = self._get(url)
        except RuntimeError as e:
            if "404" in str(e):
                return {"list": [], "page": n, "pagecount": 1, "limit": 0}
            raise
        items = self._parse_list(html)
        pagecount = self._pagecount(html)
        return {"list": items, "page": n, "pagecount": pagecount, "limit": len(items)}

    def detailContent(self, ids):
        result = []
        for vid in ids:
            html = self._get(self._abs("/view_video.php?viewkey=%s" % vid))
            result.append(self._detail_vod(vid, html))
        return {"list": result}

    def playerContent(self, flag, id, vipFlags):
        vid = id
        if "/" in id or "=" in id:
            m = re.search(r"viewkey=([0-9a-zA-Z]+)", id)
            vid = m.group(1) if m else vid
        html = self._get(self._abs("/view_video.php?viewkey=%s" % vid))
        m = re.search(r'"mediaDefinitions"\s*:\s*', html)
        if not m:
            return {"parse": 0, "msg": "页面无 mediaDefinitions（可能需要登录/地区限制）"}
        seg = html[m.end():m.end() + 20000]
        arr, depth, instr, esc, end = "", 0, False, False, None
        for k, ch in enumerate(seg):
            if instr:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    instr = False
                continue
            if ch == '"':
                instr = True
            elif ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    end = k + 1
                    break
        if not end:
            media = []
        else:
            media = json.loads(seg[:end])
        hls = [d for d in media if str(d.get("format", "")).lower() == "hls"]
        if not hls:
            return {"parse": 0, "msg": "未找到 HLS 播放地址"}
        byq = {}
        for d in hls:
            q = str(d.get("quality") or "")
            byq[q] = d["videoUrl"]
        pick = None
        for q in QUALITY_ORDER:
            if q in byq:
                pick = byq[q]
                break
        if not pick:
            pick = list(byq.values())[0]
        return {
            "parse": 0,
            "url": pick,
            "header": {
                "User-Agent": self.ua,
                "Referer": self.play_referer,
            },
        }
