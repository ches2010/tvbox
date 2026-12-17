"""TVBox 站点源 — 黄色仓库 HSCK (https://hsck59.25img.com/) — CatVodSpider Python 爬虫。

站点结构（2026-12-17 用备用域 m0m4m1.mnmnmnmnmnmn.com 实测，同一套站）：
  - 苹果CMS 风格 stui 模板，服务端渲染 HTML；
  - 首页 / ，分页 /?p={pg}；分类 /?type={tid}&p={pg}
    （type: ycgc 国产新片 / gcjp 國產舊篇 / wz 无码中文字幕 / yz 有码中文字幕 / rw 日本无码 /
      ry 日本有码 / qp 骑兵破解 / gc 国产视频 / om 欧美高清 / dm 动漫剧情）；
  - 搜索 /?search2=ndafeoafa&search={kw} ，分页加 &p={pg}；
  - 列表：ul.stui-vodlist li > .stui-vodlist__box，a.stui-vodlist__thumb@href (/view/?id=xxx)、
    @title、@data-original 封面；每页 40 条；
    总页数在页脚脚本 bootstrapPaginator({ totalPages: N }) 里（页面分页按钮本身是 JS 渲染）；
  - 详情 /view/?id={id}：h3.title（第 2 个才是片名）、img#video_img 的 src 就是 m3u8 直链、
    alt 是封面，页面有「时间：YYYY-MM-DD」；
  - 播放：m3u8 为普通 HLS（分片相对地址），CDN 域可能为 t0.97img.com / t27.cdn2020.com 等，无需 Referer。

注意：主域名在部分网络不可达，爬虫按 ext.site_url → ext.backup_sites 顺序自动尝试并记住可用域。
"""
import json
import re
from html import unescape
from urllib.parse import quote, urljoin

from base.spider import Spider as BaseSpider

TIMEOUT = 15000
PAGE_SIZE = 40


class Spider(BaseSpider):
    # ============ 初始化 ============
    def init(self, extend=""):
        opt = json.loads(extend) if extend else {}
        main = str(opt.get("site_url") or "https://hsck59.25img.com/").strip()
        backups = str(opt.get("backup_sites") or "").strip()
        hosts = [main]
        if backups:
            hosts.extend(x.strip() for x in re.split(r"[,;\s]+", backups) if x.strip())
        clean = []
        for h in hosts:
            h = h.rstrip("/")
            if h and h not in clean:
                clean.append(h)
        self.hosts = clean
        self.ua = str(self.net.getUserAgent() or "") or \
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"

    # ============ 请求（带备用域切换） ============
    def _get(self, path):
        opts = {
            "timeout": TIMEOUT,
            "headers": {
                "User-Agent": self.ua,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9",
            },
        }
        last_err = "未知错误"
        for i, host in enumerate(list(self.hosts)):
            url = host + path
            resp = self.net.req(url, opts)
            if resp.get("error"):
                last_err = "%s: %s" % (host, resp["error"])
                continue
            code = resp.get("code") or 0
            content = resp.get("content") or ""
            if not isinstance(content, str):
                content = content.decode("utf-8", "replace") if isinstance(content, (bytes, bytearray)) else str(content)
            if code >= 400:
                last_err = "%s HTTP %s" % (host, code)
                continue
            if "stui-vodlist" not in content and 'id="video_img"' not in content and "<title>" not in content:
                last_err = "%s 返回内容异常" % host
                continue
            if i:  # 成功：把可用域提到最前
                self.hosts.insert(0, self.hosts.pop(i))
            return content
        raise RuntimeError("所有站点域名均请求失败（%s）" % last_err)

    def _abs(self, url):
        url = str(url or "")
        if re.match(r"^https?://", url):
            return url
        base = self.hosts[0] if self.hosts else ""
        return base + (url if url.startswith("/") else "/" + url)

    @staticmethod
    def _clean(text):
        return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", str(text or "")))).strip()

    # ============ 列表解析 ============
    def _parse_list(self, html):
        items, seen = [], set()
        for m in re.finditer(r'<a\b[^>]*class="[^"]*stui-vodlist__thumb[^"]*"(.*?)</a>\s*(?:<div class="stui-vodlist__detail">.*?</div>)?', html, re.S):
            chunk = m.group(0)
            a = re.search(r'<a\b[^>]*href="([^"]+)"', chunk)
            if not a:
                continue
            href = a.group(1)
            if "/view/" not in href:
                continue
            vid = self._abs(href)
            if vid in seen:
                continue
            seen.add(vid)
            t = re.search(r'<a\b[^>]*\btitle="([^"]*)"', chunk)
            name = self._clean(t.group(1)) if t else ""
            if not name:
                d = re.search(r'<h4 class="title".*?<a\b[^>]*>(.*?)</a>', chunk, re.S)
                name = self._clean(d.group(1)) if d else ""
            pic = re.search(r'data-original="([^"]+)"', chunk)
            if not pic:
                pic = re.search(r'background-image:\s*url\(&quot;([^&]+)&quot;\)', chunk) or \
                      re.search(r"background-image:\s*url\('([^']+)'\)", chunk)
            dur = re.search(r'<span class="pic-text text-right">([^<]*)</span>', chunk)
            items.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": self._abs(pic.group(1)) if pic else "",
                "vod_remarks": self._clean(dur.group(1)) if dur else "",
            })
        return items

    def _pagecount(self, html):
        m = re.search(r"totalPages\s*:\s*(\d+)", html)
        return int(m.group(1)) if m else 0

    # ============ 分类 ============
    def _categories(self):
        html = self._get("/")
        cats, seen = [], set()
        for m in re.finditer(r'<a\b[^>]*href="/\?type=([a-zA-Z0-9]+)&(?:amp;)?p=1"[^>]*>(.*?)</a>', html, re.S):
            tid, raw = m.group(1), m.group(2)
            raw = re.sub(r'<span class="count[^"]*">.*?</span>', " ", raw, flags=re.S)
            name = self._clean(raw)
            if not name or tid in seen:
                continue
            seen.add(tid)
            cats.append({"type_id": tid, "type_name": name})
        return cats

    def homeContent(self, filter):
        classes = [{"type_id": "home", "type_name": "最新"}]
        try:
            classes.extend(self._categories())
        except Exception:
            for tid, name in (("ycgc", "国产新片"), ("gcjp", "國產舊篇"), ("wz", "无码中文字幕"),
                              ("yz", "有码中文字幕"), ("rw", "日本无码"), ("ry", "日本有码"),
                              ("qp", "骑兵破解"), ("gc", "国产视频"), ("om", "欧美高清"), ("dm", "动漫剧情")):
                classes.append({"type_id": tid, "type_name": name})
        return {"class": classes}

    # ============ 首页推荐 ============
    def homeVideoContent(self):
        return {"list": self._parse_list(self._get("/"))}

    # ============ 分类列表 ============
    def categoryContent(self, tid, pg, filter, extend):
        n = max(1, int(str(pg or 1)))
        tid = str(tid or "home")
        if tid == "home":
            path = "/" if n <= 1 else "/?p=%d" % n
        else:
            path = "/?type=%s&p=%d" % (quote(tid, safe=""), n)
        html = self._get(path)
        items = self._parse_list(html)
        pagecount = self._pagecount(html)
        if pagecount and n > pagecount:          # 超出总页数：站点会绕回第 1 页内容，这里直接回空
            items = []
        return {"list": items, "page": n, "pagecount": int(pagecount or 1),
                "limit": len(items) or PAGE_SIZE}

    # ============ 搜索 ============
    def searchContent(self, key, quick, pg):
        kw = self._clean(key)
        if not kw:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0}
        n = max(1, int(str(pg or 1)))
        path = "/?search2=ndafeoafa&search=" + quote(kw, safe="")
        if n > 1:
            path = "/?p=%d&search2=ndafeoafa&search=%s" % (n, quote(kw, safe=""))
        html = self._get(path)
        items = self._parse_list(html)
        pagecount = self._pagecount(html)
        if pagecount and n > pagecount:
            items = []
        return {"list": items, "page": n, "pagecount": int(pagecount or 1),
                "limit": len(items) or PAGE_SIZE}

    # ============ 详情 ============
    def _detail_vod(self, vid, html):
        name = ""
        for m in re.finditer(r'<h3[^>]*class="[^"]*title[^"]*"[^>]*>(.*?)</h3>', html, re.S):
            t = self._clean(m.group(1))
            if t and t != "目录" and t != "为你推荐":
                name = t
                break
        if not name:
            m = re.search(r"<title>(.*?)</title>", html, re.S)
            name = self._clean(m.group(1)).split(" - ")[0] if m else ""

        pic, play = "", ""
        m = re.search(r'<img\b[^>]*id="video_img"[^>]*>', html)
        if m:
            tag = m.group(0)
            a = re.search(r'\balt="([^"]*)"', tag)
            s = re.search(r'\bsrc="([^"]+)"', tag)
            pic = self._abs(a.group(1)) if a else ""
            play = self._abs(s.group(1)) if s else ""
        if not play:
            m = re.search(r'<video\b[^>]*>.*?<source\b[^>]*src="([^"]+)"', html, re.S)
            play = self._abs(m.group(1)) if m else ""

        year = ""
        m = re.search(r"时间：\s*(\d{4})", html)
        if m:
            year = m.group(1)

        return {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic,
            "vod_remarks": "",
            "vod_year": year,
            "vod_area": "",
            "vod_actor": "",
            "vod_director": "",
            "vod_content": name,
            "type_name": "",
            "vod_play_from": "默认" if play else "",
            "vod_play_url": ("正片$" + play) if play else "",
        }

    def detailContent(self, ids):
        result = []
        for vid in ids:
            url = self._abs(vid)
            html = self._get(url.replace(self.hosts[0], "", 1) if url.startswith(self.hosts[0]) else url)
            vod = self._detail_vod(vid, html)
            if not vod.get("vod_play_url"):
                vod["vod_remarks"] = "无播放源"
            result.append(vod)
        return {"list": result}

    # ============ 播放 ============
    MEDIA_RE = re.compile(r"\.(m3u8|mp4|flv|mkv|mpd)(?:[/?#]|$)", re.I)

    def playerContent(self, flag, id, vipFlags):
        val = self._abs(id)
        header = {"User-Agent": self.ua, "Referer": (self.hosts[0] if self.hosts else "") + "/"}
        if self.MEDIA_RE.search(val.split("#")[0]):
            return {"parse": 0, "url": val, "header": header}
        # 非直链：当作详情页地址现抓
        path = val
        for h in self.hosts:
            if path.startswith(h):
                path = path[len(h):] or "/"
                break
        html = self._get(path)
        vod = self._detail_vod(id, html)
        pu = vod.get("vod_play_url") or ""
        if "$" in pu:
            return {"parse": 0, "url": pu.split("$", 1)[1], "header": header}
        return {"parse": 0, "msg": "未找到播放地址"}
