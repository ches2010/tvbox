"""TVBox 站点源 — KBJSVIP (https://k4.kbjsvip.win/) — CatVodSpider Python 爬虫。

站点结构（2026-12-17 由用户浏览器提供的首页/详情页 HTML 侦察；主机端连该域名会被重置/被 Cloudflare 挑战拦截，无法自行请求）：
  - WordPress + retroTube 主题 + clean-tube-player 插件；
  - 首页 /page/{pg}/ 为 Latest videos（每页约 16 条，实测共 1845 页），
    /?filter=latest|longest|popular|random 切换排序；
  - 分类：/category/{slug}/ ，分页 /category/{slug}/page/{pg}/（菜单里 5 个：
    korean-bj / sns / vip / movie-sex-scene / svip）；
  - 搜索：/?s={kw}（RankMath SearchAction 声明；站点无搜索表单 UI，未实测）；
  - 列表卡片 article.loop-video：a@href、a@title、img.video-main-thumb@src、span.duration；
  - 详情页：h1.entry-title、og:image、meta[itemprop=duration]、#video-actors、.tags-list；
  - 播放：详情页 iframe 指向
    /wp-content/plugins/clean-tube-player/public/player-x.php?z=<z>，
    z 反转后 urlsafe-base64 解码得到 "post_id=..&type=video&tag=<video ...><source src=mp4>"，
    解出的是 CDN 上的 mp4 直链（如 https://<hash>.vvip.win/<file>.mp4）。

限制：整站 Cloudflare 托管挑战 + 该域名在本机不可达；CDN 对非白名单来源 302 到 google.com。
"""
import base64
import json
import re
from html import unescape
from urllib.parse import parse_qs, quote, urljoin

from base.spider import Spider as BaseSpider

TIMEOUT = 15000
CHALLENGE_MARKS = ("Just a moment", "_cf_chl_opt", "challenge-platform", "cf_chl_")
FILTERS = [("latest", "最新"), ("longest", "最长"), ("popular", "热门"), ("random", "随机")]


class Spider(BaseSpider):
    # ============ 初始化 ============
    def init(self, extend=""):
        opt = json.loads(extend) if extend else {}
        site = str(opt.get("site_url") or "https://k4.kbjsvip.win/")
        self.site = site.rstrip("/")
        parts = self.site.split("/")
        if len(parts) >= 4:            # 容忍 site_url 带路径
            self.site = "/".join(parts[:3])
        self.ua = str(self.net.getUserAgent() or "") or \
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"

    # ============ 请求 ============
    def _get(self, url):
        opts = {
            "timeout": TIMEOUT,
            "headers": {
                "User-Agent": self.ua,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            },
        }
        resp = self.net.req(url, opts)
        if resp.get("error"):
            raise RuntimeError("请求失败: %s" % resp["error"])
        code = resp.get("code") or 0
        content = resp.get("content") or ""
        if not isinstance(content, str):
            content = content.decode("utf-8", "replace") if isinstance(content, (bytes, bytearray)) else str(content)
        if code >= 400:
            if any(k in content for k in CHALLENGE_MARKS):
                raise RuntimeError("被 Cloudflare 人机验证拦截（HTTP %s）：%s" % (code, url))
            raise RuntimeError("HTTP %s: %s" % (code, url))
        if any(k in content for k in CHALLENGE_MARKS) and "loop-video" not in content and "entry-title" not in content:
            raise RuntimeError("返回的是 Cloudflare 验证页而不是站点内容: %s" % url)
        return content

    def _abs(self, url):
        url = str(url or "")
        if re.match(r"^https?://", url):
            return url
        return urljoin(self.site + "/", url)

    @staticmethod
    def _clean(text):
        return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", str(text or "")))).strip()

    # ============ 列表解析 ============
    def _main_scope(self, html):
        m = re.search(r"<main\b[^>]*>(.*?)</main>", html, re.S)
        return m.group(1) if m else html

    def _parse_list(self, html):
        scope = self._main_scope(html)
        items, seen = [], set()
        for chunk in scope.split('<article ')[1:]:
            if "loop-video" not in chunk[:400]:
                continue
            a = re.search(r'<a\b[^>]*href="([^"]+)"', chunk)
            if not a:
                continue
            vid = self._abs(a.group(1))
            if vid in seen:
                continue
            seen.add(vid)
            t = re.search(r'<a\b[^>]*\btitle="([^"]*)"', chunk) or \
                re.search(r'<a\b[^>]*\bdata-title="([^"]*)"', chunk)
            name = self._clean(t.group(1)) if t else ""
            if not name:
                h = re.search(r'<header class="entry-header">\s*<span[^>]*>(.*?)</span>', chunk, re.S)
                name = self._clean(h.group(1)) if h else ""
            pic = re.search(r'<img\b[^>]*class="[^"]*video-main-thumb[^"]*"[^>]*src="([^"]+)"', chunk) or \
                re.search(r'<img\b[^>]*src="([^"]+)"', chunk)
            dur = re.search(r'<span class="duration">.*?</i>\s*([^<]+?)\s*</span>', chunk, re.S)
            items.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": self._abs(pic.group(1)) if pic else "",
                "vod_remarks": self._clean(dur.group(1)) if dur else "",
            })
        return items

    def _pagecount(self, html):
        m = re.search(r'<div class="pagination">(.*?)</div>', html, re.S)
        if not m:
            return 0
        block = m.group(1)
        nums = [int(x) for x in re.findall(r"/page/(\d+)/", block)]
        if not nums:
            last = re.search(r'href="([^"]+)"[^>]*>\s*Last\s*<', block)
            if last:
                n = re.search(r"/page/(\d+)/", last.group(1))
                if n:
                    nums.append(int(n.group(1)))
        if not nums:
            nums = [int(x) for x in re.findall(r'<span>\s*(\d+)\s*</span>', block)]
        return max(nums) if nums else 0

    # ============ 分类 ============
    def _categories(self):
        html = self._get(self.site + "/")
        cats, seen = [], set()
        for m in re.finditer(r'<li[^>]*class="[^"]*menu-item[^"]*"[^>]*>\s*<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html, re.S):
            href, name = m.group(1), self._clean(m.group(2))
            mm = re.search(r"/category/([^/\"?#]+)/?", href)
            if not mm or not name or mm.group(1) in seen:
                continue
            seen.add(mm.group(1))
            cats.append({"type_id": "cat:" + mm.group(1), "type_name": name})
        return cats

    def homeContent(self, filter):
        classes = [{"type_id": "home", "type_name": "最新"}]
        try:
            classes.extend(self._categories())
        except Exception:
            # 兜底：菜单里固定 5 个分类
            for slug, name in (("korean-bj", "KOREAN BJ"), ("sns", "SNS"), ("vip", "VIP"),
                               ("movie-sex-scene", "Movie Sex Scene"), ("svip", "SVIP")):
                classes.append({"type_id": "cat:" + slug, "type_name": name})
        sort_filter = {
            "key": "filter",
            "name": "排序",
            "init": "latest",
            "value": [{"n": n, "v": v} for v, n in FILTERS],
        }
        return {"class": classes, "filters": {c["type_id"]: [sort_filter] for c in classes}}

    # ============ 首页推荐 ============
    def homeVideoContent(self):
        return {"list": self._parse_list(self._get(self.site + "/"))}

    # ============ 分类列表 ============
    def categoryContent(self, tid, pg, filter, extend):
        n = max(1, int(str(pg or 1)))
        tid = str(tid or "home")
        if tid.startswith("cat:"):
            base = "%s/category/%s/" % (self.site, quote(tid[4:], safe=""))
        else:
            base = self.site + "/"
        url = base if n <= 1 else base + "page/%d/" % n
        flt = ""
        if isinstance(extend, dict):
            flt = str(extend.get("filter") or "")
        if flt and flt != "latest":
            url += "?filter=" + quote(flt, safe="")
        html = self._get(url)
        items = self._parse_list(html)
        pagecount = self._pagecount(html)
        return {"list": items, "page": n, "pagecount": int(pagecount or 1), "limit": len(items)}

    # ============ 搜索 ============
    def searchContent(self, key, quick, pg):
        kw = self._clean(key)
        if not kw:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0}
        n = max(1, int(str(pg or 1)))
        if n <= 1:
            url = self.site + "/?s=" + quote(kw, safe="")
        else:
            url = self.site + "/page/%d/?s=%s" % (n, quote(kw, safe=""))
        html = self._get(url)
        items = self._parse_list(html)
        pagecount = self._pagecount(html)
        return {"list": items, "page": n, "pagecount": int(pagecount or 1), "limit": len(items)}

    # ============ 播放地址（player-x.php?z= 解码） ============
    @staticmethod
    def _decode_z(z):
        """z 反转后 urlsafe base64 解码 -> "post_id=..&type=video&tag=<video...>" """
        try:
            raw = z[::-1]
            raw += "=" * (-len(raw) % 4)
            dec = base64.urlsafe_b64decode(raw.encode("ascii")).decode("utf-8", "replace")
        except Exception:
            return ""
        qs = parse_qs(dec, keep_blank_values=True)
        tag = (qs.get("tag") or [""])[0]
        if not tag:
            # 兼容直接把 url 放其它字段的情况
            for v in qs.values():
                if v and ("http" in v[0]):
                    return unescape(v[0])
            return ""
        m = re.search(r'<source\b[^>]*src="([^"]+)"', tag) or \
            re.search(r'<video\b[^>]*src="([^"]+)"', tag) or \
            re.search(r'(https?://[^\s"\'<>]+\.(?:mp4|m3u8|webm)[^\s"\'<>]*)', tag)
        return unescape(m.group(1)) if m else ""

    def _play_from_html(self, html):
        for m in re.finditer(r'<iframe\b[^>]*src="([^"]+)"', html):
            src = unescape(m.group(1))
            zm = re.search(r"[?&]z=([^&\"']+)", src)
            if "player-x.php" in src and zm:
                u = self._decode_z(zm.group(1))
                if u:
                    return u
        # 兜底：详情页直接 <video><source>
        m = re.search(r'<video\b[^>]*>(.*?)</video>', html, re.S)
        if m:
            s = re.search(r'<source\b[^>]*src="([^"]+)"', m.group(1))
            if s:
                return unescape(s.group(1))
        return ""

    # ============ 详情 ============
    @staticmethod
    def _iso_duration(s):
        m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", str(s or ""))
        if not m or not any(m.groups()):
            return ""
        d, h, mi, se = (int(x or 0) for x in m.groups())
        h += d * 24
        if h:
            return "%d:%02d:%02d" % (h, mi, se)
        return "%d:%02d" % (mi, se)

    def _detail_vod(self, vid, html):
        name = ""
        m = re.search(r'<h1[^>]*class="[^"]*entry-title[^"]*"[^>]*>(.*?)</h1>', html, re.S)
        if m:
            name = self._clean(m.group(1))
        if not name:
            m = re.search(r'<meta\b[^>]*property="og:title"[^>]*content="([^"]*)"', html)
            name = self._clean(m.group(1)) if m else ""

        pic = ""
        m = re.search(r'<meta\b[^>]*property="og:image"[^>]*content="([^"]*)"', html)
        if m:
            pic = self._abs(m.group(1))

        content = ""
        m = re.search(r'<meta\b[^>]*itemprop="description"[^>]*content="([^"]*)"', html)
        if m:
            content = self._clean(m.group(1))
        if not content:
            m = re.search(r'<meta\b[^>]*name="description"[^>]*content="([^"]*)"', html)
            content = self._clean(m.group(1)) if m else ""

        remarks = ""
        m = re.search(r'<meta\b[^>]*itemprop="duration"[^>]*content="([^"]*)"', html)
        if m:
            remarks = self._iso_duration(m.group(1))

        year = ""
        m = re.search(r'<meta\b[^>]*itemprop="uploadDate"[^>]*content="(\d{4})', html)
        if m:
            year = m.group(1)
        if not year:
            m = re.search(r'id="video-date"[^>]*>.*?(\d{4})', html, re.S)
            year = m.group(1) if m else ""

        actors = []
        m = re.search(r'<div id="video-actors">(.*?)</div>', html, re.S)
        if m:
            for a in re.finditer(r'<a\b[^>]*title="([^"]*)"', m.group(1)):
                t = self._clean(a.group(1))
                if t and t not in actors:
                    actors.append(t)

        cats = []
        m = re.search(r'<div class="tags-list">(.*?)</div>', html, re.S)
        if m:
            for a in re.finditer(r'<a\b[^>]*>(.*?)</a>', m.group(1), re.S):
                t = self._clean(a.group(1))
                if t and t not in cats:
                    cats.append(t)

        play = self._play_from_html(html)
        return {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic,
            "vod_remarks": remarks,
            "vod_year": year,
            "vod_area": "",
            "vod_actor": ", ".join(actors),
            "vod_director": "",
            "vod_content": content,
            "type_name": ", ".join(cats),
            "vod_play_from": "默认" if play else "",
            "vod_play_url": ("正片$" + play) if play else "",
        }

    def detailContent(self, ids):
        result = []
        for vid in ids:
            url = self._abs(vid)
            html = self._get(url)
            vod = self._detail_vod(vid, html)
            if not vod.get("vod_play_url"):
                vod["vod_remarks"] = "无播放源"
            result.append(vod)
        return {"list": result}

    # ============ 播放 ============
    MEDIA_RE = re.compile(r"\.(m3u8|mp4|flv|mkv|webm|mpd)(?:[/?#]|$)", re.I)

    def playerContent(self, flag, id, vipFlags):
        val = str(id or "").strip()
        header = {"User-Agent": self.ua, "Referer": self.site + "/"}
        if self.MEDIA_RE.search(val.split("#")[0]):
            return {"parse": 0, "url": self._abs(val), "header": header}
        # 传入的是 player-x 的 iframe 地址
        zm = re.search(r"[?&]z=([^&\"']+)", val)
        if "player-x.php" in val and zm:
            u = self._decode_z(zm.group(1))
            if u:
                return {"parse": 0, "url": self._abs(u), "header": header}
            return {"parse": 0, "msg": "播放参数解码失败"}
        # 传入的是详情页地址
        html = self._get(self._abs(val))
        u = self._play_from_html(html)
        if not u:
            return {"parse": 0, "msg": "未找到播放地址"}
        return {"parse": 0, "url": self._abs(u), "header": header}
