"""TVBox 站点源 — 黄果短剧 (https://121722.hgdjh64.lol/) — CatVodSpider Python 爬虫。

站点结构（2026-12-17 主机实测）：
  - uni-app SPA（/pc/?tab=theater），数据来自同源 JSON API：{site}/api/v1
  - 分类：GET /categories → [{id,name}]（黄果原创🔥 / AI成人短剧 / 果果女神日记 / AI成人漫剧 / AI魔改）
  - 列表：GET /dramas/home?page=&page_size=20&order=newest|hot|liked[&category_id=]
  - 搜索：GET /dramas/search?q=&page=&page_size=20
  - 详情：GET /dramas/{id} ；剧集：GET /dramas/{id}/episodes → [{id,number,title,access_type,locked,...}]
  - 播放：POST /episodes/{episode_id}/play?playback_client=pc（无正文）→ {locked, video_url: /api/v1/episodes/{id}/media/index.m3u8?ticket=...}
    该 m3u8 为 AES-128 加密的 HLS（#EXT-X-KEY URI 与分片地址均为绝对地址）
  - 封面：GET /api/v1/public/dramas/{id}/cover[/thumb] 返回 JSON 描述，routes[].url 是 .enc 文件，
    encoding=xor-prefix-v1：前 min(100, len) 字节与 b"hgaz-cover-v1" 循环异或；必须经本机代理解码后给 App。

重要限制（站点本身）：每部剧只有 number=0 的“预告”是免费未锁定的；其余正片 access_type=vip、locked=true，
未登录/未开通 VIP 时播放接口只返回 locked=true 且 video_url 为空。本爬虫不绕过 VIP：
  - 锁定剧集仍列在剧集表里（名称后加 [VIP]），点播时返回明确提示；
  - 如用户有自己的账号令牌，可在 config 的 ext 里填 "token": "<Bearer token>"，请求会带 Authorization。
"""
import json
import math
from urllib.parse import urlencode, quote

from base.spider import Spider as BaseSpider

TIMEOUT = 15000
PAGE_SIZE = 20
COVER_KEY = b"hgaz-cover-v1"
ORDERS = [("newest", "最新"), ("hot", "热门"), ("liked", "最多喜欢")]


class Spider(BaseSpider):
    # ============ 初始化 ============
    def init(self, extend=""):
        opt = json.loads(extend) if extend else {}
        site = str(opt.get("site_url") or "https://121722.hgdjh64.lol/")
        self.site = site.rstrip("/")
        # site_url 可能带 /pc/ 之类的路径，API 在站点根
        parts = self.site.split("/")
        if len(parts) >= 4:
            self.site = "/".join(parts[:3])
        self.api = self.site + "/api/v1"
        self.ua = str(self.net.getUserAgent() or "") or \
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        self.token = str(opt.get("token") or "").strip()
        self._cover_cache = {}

    # ============ 请求 ============
    def _headers(self):
        h = {
            "User-Agent": self.ua,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "X-Client-Platform": "h5",
            "X-Client-Surface": "desktop-pc",
            "Referer": self.site + "/",
        }
        if self.token:
            h["Authorization"] = "Bearer " + self.token
        return h

    def _req(self, path, params=None, method="GET"):
        url = self.api + path
        if params:
            clean = {k: v for k, v in params.items() if v is not None and v != ""}
            if clean:
                url += "?" + urlencode(clean)
        opts = {"timeout": TIMEOUT, "headers": self._headers()}
        if method != "GET":
            opts["method"] = method
        resp = self.net.req(url, opts)
        if resp.get("error"):
            raise RuntimeError(f"请求失败: {resp['error']}")
        code = resp.get("code") or 0
        text = resp.get("content") or ""
        if not isinstance(text, str):
            text = text.decode("utf-8", "replace") if isinstance(text, (bytes, bytearray)) else str(text)
        if code >= 400:
            raise RuntimeError(f"API HTTP {code}: {path}")
        try:
            return json.loads(text)
        except Exception:
            raise RuntimeError(f"API 返回不是 JSON: {path}")

    # ============ 封面代理 ============
    def _cover_url(self, drama_id, thumb=True):
        return self.proxyUrl({"act": "cover", "id": str(drama_id), "t": "1" if thumb else "0"})

    @staticmethod
    def _decode_cover(data):
        b = bytearray(data)
        for i in range(min(100, len(b))):
            b[i] ^= COVER_KEY[i % len(COVER_KEY)]
        return bytes(b)

    def proxy(self, params):
        if str(params.get("act")) != "cover":
            return [404, "text/plain; charset=utf-8", b"not found", {}]
        did = str(params.get("id") or "")
        if not did.isdigit():
            return [400, "text/plain; charset=utf-8", b"bad id", {}]
        thumb = str(params.get("t") or "1") == "1"
        key = did + (":t" if thumb else ":f")
        hit = self._cover_cache.get(key)
        if hit:
            return hit
        try:
            desc = self._req(f"/public/dramas/{did}/cover" + ("/thumb" if thumb else ""))
            routes = desc.get("routes") or []
            if not routes or not routes[0].get("url"):
                raise RuntimeError("封面无可用线路")
            resp = self.net.req(routes[0]["url"], {
                "timeout": TIMEOUT,
                "buffer": 3,
                "headers": {"User-Agent": self.ua, "Referer": self.site + "/"},
            })
            if resp.get("error"):
                raise RuntimeError(str(resp["error"]))
            if (resp.get("code") or 0) >= 400:
                raise RuntimeError("HTTP %s" % resp["code"])
            raw = resp.get("content") or b""
            if not isinstance(raw, (bytes, bytearray)):
                raise RuntimeError("封面内容不是二进制")
            data = self._decode_cover(raw) if desc.get("encoding") == "xor-prefix-v1" else bytes(raw)
            mime = str(desc.get("mime") or "image/jpeg")
            out = [200, mime, data, {"Cache-Control": "public, max-age=3600"}]
            if len(self._cover_cache) < 64:
                self._cover_cache[key] = out
            return out
        except Exception as e:
            return [502, "text/plain; charset=utf-8", ("cover error: %s" % e).encode("utf-8"), {}]

    # ============ 条目转换 ============
    def _vod(self, it):
        did = str(it.get("id") or "")
        remarks = ""
        ec = it.get("episode_count")
        if isinstance(ec, int) and ec > 0:
            remarks = f"{ec}集"
        return {
            "vod_id": did,
            "vod_name": str(it.get("title") or ""),
            "vod_pic": self._cover_url(did, True) if did else "",
            "vod_remarks": remarks,
            "vod_tag": "",
        }

    def _paged(self, data, pg):
        items = [self._vod(x) for x in (data.get("list") or []) if isinstance(x, dict) and x.get("id")]
        total = data.get("total")
        page = int(data.get("page") or pg)
        size = int(data.get("page_size") or PAGE_SIZE)
        if isinstance(total, int) and total >= 0 and size > 0:
            pagecount = max(1, math.ceil(total / size))
        else:
            pagecount = 1
        return {"list": items, "page": page, "pagecount": pagecount, "limit": size}

    # ============ 入口 1：分类与筛选 ============
    def homeContent(self, filter):
        classes = [{"type_id": "all", "type_name": "全部短剧"}]
        try:
            data = self._req("/categories")
            for c in data.get("list") or []:
                if c.get("id") is not None and c.get("name"):
                    classes.append({"type_id": "cat:" + str(c["id"]), "type_name": str(c["name"])})
        except Exception:
            if len(classes) == 1:
                raise
        order_filter = {
            "key": "order",
            "name": "排序",
            "init": "newest",
            "value": [{"n": n, "v": v} for v, n in ORDERS],
        }
        return {"class": classes, "filters": {c["type_id"]: [order_filter] for c in classes}}

    # ============ 入口 2：首页推荐 ============
    def homeVideoContent(self):
        data = self._req("/dramas/home", {"page": 1, "page_size": PAGE_SIZE, "order": "newest"})
        return {"list": [self._vod(x) for x in (data.get("list") or []) if x.get("id")]}

    # ============ 入口 3：分类列表 ============
    def categoryContent(self, tid, pg, filter, extend):
        n = max(1, int(str(pg or 1)))
        order = "newest"
        if isinstance(extend, dict) and extend.get("order") in ("newest", "hot", "liked"):
            order = str(extend["order"])
        params = {"page": n, "page_size": PAGE_SIZE, "order": order}
        tid = str(tid or "all")
        if tid.startswith("cat:"):
            cid = tid[4:]
            if cid.isdigit():
                params["category_id"] = cid
        data = self._req("/dramas/home", params)
        return self._paged(data, n)

    # ============ 入口 4：搜索 ============
    def searchContent(self, key, quick, pg):
        kw = str(key or "").strip()
        if not kw:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0}
        n = max(1, int(str(pg or 1)))
        data = self._req("/dramas/search", {"q": kw, "page": n, "page_size": PAGE_SIZE})
        return self._paged(data, n)

    # ============ 入口 5：详情 ============
    def detailContent(self, ids):
        result = []
        for vid in ids:
            did = str(vid or "").strip()
            if not did.isdigit():
                raise RuntimeError("无效的剧集 ID: %s" % vid)
            d = self._req(f"/dramas/{did}")
            eps_data = self._req(f"/dramas/{did}/episodes")
            episodes = [e for e in (eps_data.get("list") or []) if e.get("id") is not None]
            episodes.sort(key=lambda e: (e.get("number") if isinstance(e.get("number"), int) else 0))

            lines = []
            for e in episodes:
                title = str(e.get("title") or ("第%s集" % (e.get("number", 0) + 1))).strip()
                locked = bool(e.get("locked")) or (str(e.get("access_type") or "") == "vip")
                name = f"{title} [VIP]" if locked else title
                lines.append((name, str(e["id"])))

            play_from = "默认" if lines else ""
            play_url = "#".join(
                "%s$%s" % (n.replace("$", "").replace("#", ""), v) for n, v in lines
            ) if lines else ""

            tags = d.get("tags") if isinstance(d.get("tags"), list) else []
            content = str(d.get("description") or "")
            if tags:
                content = (content + "\n标签：" + "、".join(str(t) for t in tags)).strip()

            result.append({
                "vod_id": did,
                "vod_name": str(d.get("title") or ""),
                "vod_pic": self._cover_url(did, False),
                "vod_remarks": f"{len(episodes)}集" if episodes else "",
                "vod_year": "",
                "vod_area": "",
                "vod_actor": "",
                "vod_director": "",
                "vod_content": content,
                "type_name": str(d.get("category") or ""),
                "vod_play_from": play_from,
                "vod_play_url": play_url,
            })
        return {"list": result}

    # ============ 入口 6：播放 ============
    @staticmethod
    def _abs_media(url):
        url = str(url or "")
        if url.startswith("http://") or url.startswith("https://"):
            return url
        if url.startswith("/"):
            return url  # 由调用方补站点根
        return url

    def playerContent(self, flag, id, vipFlags):
        eid = str(id or "").strip()
        if not eid.isdigit():
            return {"parse": 0, "msg": "无效的剧集 ID"}
        data = self._req(f"/episodes/{eid}/play?playback_client=pc", method="POST")
        url = str(data.get("video_url") or "").strip()
        if data.get("locked") or not url:
            return {"parse": 0, "msg": "该集需要 VIP 会员（每部剧仅“预告”可免费观看）"}
        if url.startswith("/"):
            url = self.site + url
        elif not url.startswith("http"):
            url = self.site + "/" + url
        return {
            "parse": 0,
            "url": url,
            "header": {
                "User-Agent": self.ua,
                "Referer": self.site + "/",
            },
        }
