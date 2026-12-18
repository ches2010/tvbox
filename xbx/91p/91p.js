// FongMi / OK影视 / 影视仓 QuickJS Spider
// 目标站点：https://91porn.fans/（九色视频 / 91PORNY，服务端渲染 HTML）
// 仅实现公开页面解析；站内内容与版权归原站点所有。
import { Spider, htmlQuery, page } from "catvod";
const SITE = "https://www.91pn181.sbs";
const PUBLISH_JS = "https://res.kingslord.com/dizhi/publish.js";
const PAGE_SIZE = 24;
const REQUEST_TIMEOUT = 20000;
const HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9",
};
const CATEGORIES = [
    { id: "video", name: "视频" },
    { id: "videos_latest", name: "蝌蚪·最近更新" },
    { id: "videos_top", name: "蝌蚪·最高评分" },
    { id: "videos_popular", name: "蝌蚪·最受欢迎" },
    { id: "vod", name: "精品" },
    { id: "vod_original", name: "精品·原创" },
    { id: "vod_repost", name: "精品·转发" },
    { id: "vod_sponsor", name: "精品·赞助" },
];
const VOD_CATEGORY_PATHS = {
    vod_original: "原创",
    vod_repost: "转发",
    vod_sponsor: "赞助",
};
const DETAIL_PATH = /^\/(?:video\/view(?:hd)?\/[^/?#\s]+|vod\/view\/[^/?#\s]+|videos\/view\/\d+\/[^/?#\s]+\/?)$/;
function clean(value) {
    return String(value == null ? "" : value).replace(/\s+/g, " ").trim();
}
function normalizeSite(value) {
    const site = clean(value).replace(/\/+$/, "");
    if (!site) return SITE;
    if (!/^https?:\/\//i.test(site)) throw new Error("ext.site 必须以 http:// 或 https:// 开头");
    return site;
}
function toPathId(value) {
    let raw = clean(value).replace(/&amp;/gi, "&").replace(/#.*$/, "");
    if (!raw) return "";
    if (raw.startsWith("//")) raw = "https:" + raw;
    if (/^https?:\/\//i.test(raw)) {
        const match = /^https?:\/\/[^/]+(\/.*)?$/i.exec(raw);
        raw = match && match[1] ? match[1] : "";
    }
    if (!raw || raw === "/") return "";
    return raw.startsWith("/") ? raw : "/" + raw;
}
function normalizeUrl(site, value) {
    let url = clean(value).replace(/&amp;/gi, "&");
    if (!url) return "";
    if (url.startsWith("//")) return "https:" + url;
    if (/^https?:\/\//i.test(url)) return url;
    if (site && url.startsWith("/")) return site + url;
    return "";
}
function extractBackgroundUrl(site, style) {
    const raw = String(style == null ? "" : style);
    const match = /url\(\s*['"]?([^'")]+)['"]?\s*\)/i.exec(raw);
    if (!match) return "";
    return normalizeUrl(site, clean(match[1]));
}
function maxPageFromRows(rows) {
    let max = 0;
    for (const row of Array.isArray(rows) ? rows : []) {
        const text = clean(row && row.text);
        if (/^\d+$/.test(text)) {
            const value = parseInt(text, 10);
            if (value > max) max = value;
        }
        const href = clean(row && row.href);
        if (!href) continue;
        let match = /[?&]page=(\d+)/i.exec(href);
        if (!match) {
            const path = href.replace(/[?#].*$/, "");
            match = /\/(\d+)\/?$/.exec(path);
        }
        if (match) {
            const value = parseInt(match[1], 10);
            if (value > max) max = value;
        }
    }
    return max > 0 ? max : 1;
}
function parseListing(site, html) {
    const result = htmlQuery(html, {
        queries: {
            items: {
                selector: "div.colVideoList",
                maxRows: 1024,
                fields: {
                    href: { selector: "a.display", attribute: "href" },
                    picStyle: { selector: "div.img", attribute: "style" },
                    picTitle: { selector: "div.img", attribute: "title" },
                    title: { selector: "a.title" },
                    duration: { selector: "small.layer" },
                    quality: { selector: "small.vip-layer" },
                },
            },
            pages: {
                selector: "ul.pagination .page-link",
                maxRows: 64,
                fields: { text: {}, href: { attribute: "href" } },
            },
        },
    });
    const rows = Array.isArray(result.items) ? result.items : [];
    const output = [];
    const seen = new Set();
    for (const row of rows) {
        const id = toPathId(row.href);
        if (!id || seen.has(id) || !DETAIL_PATH.test(id)) continue;
        const title = clean(row.title) || clean(row.picTitle);
        if (!title) continue;
        seen.add(id);
        const duration = clean(row.duration);
        const quality = clean(row.quality);
        output.push({
            vod_id: id,
            vod_name: title,
            vod_pic: extractBackgroundUrl(site, row.picStyle),
            vod_remarks: [duration, quality].filter((part) => part).join(" "),
        });
    }
    return { list: output, pagecount: maxPageFromRows(result.pages) };
}
function parseDetail(site, html, id) {
    const result = htmlQuery(html, {
        queries: {
            heading: { selector: "h4.container-title", maxRows: 1, fields: { text: {} } },
            video: { selector: "video#video-play", maxRows: 1, fields: { src: { attribute: "data-src" }, poster: { attribute: "data-poster" } } },
            source: { selector: "video#video-play source", maxRows: 1, fields: { src: { attribute: "src" } } },
            ogTitle: { selector: 'meta[property="og:title"]', maxRows: 1, fields: { content: { attribute: "content" } } },
            ogImage: { selector: 'meta[property="og:image"]', maxRows: 1, fields: { content: { attribute: "content" } } },
            description: { selector: 'meta[name="description"]', maxRows: 1, fields: { content: { attribute: "content" } } },
            author: { selector: "#videoShowTabAbout a", maxRows: 1, fields: { text: {} } },
            metaRows: { selector: "#videoShowTabAbout div.d-inline-block", maxRows: 6, fields: { text: {} } },
            about: { selector: "#videoShowTabAbout", maxRows: 1, fields: { text: {} } },
        },
    });
    const first = (name) => (Array.isArray(result[name]) && result[name].length ? result[name][0] : null);
    const headingRow = first("heading");
    const videoRow = first("video");
    const sourceRow = first("source");
    const ogTitleRow = first("ogTitle");
    const ogImageRow = first("ogImage");
    const descriptionRow = first("description");
    const authorRow = first("author");
    const aboutRow = first("about");
    const name = clean(headingRow && headingRow.text) || clean(ogTitleRow && ogTitleRow.content);
    const playUrl = normalizeUrl(site, (videoRow && videoRow.src) || (sourceRow && sourceRow.src));
    if (!name || !playUrl) return null;
    const poster = normalizeUrl(site, (videoRow && videoRow.poster) || (ogImageRow && ogImageRow.content));
    const metaTexts = (Array.isArray(result.metaRows) ? result.metaRows : [])
        .map((row) => clean(row && row.text))
        .filter((text) => text);
    const author = clean(authorRow && authorRow.text) || metaTexts[0] || "";
    const date = metaTexts.length > 1 ? metaTexts[1] : "";
    const aboutText = clean(aboutRow && aboutRow.text);
    const viewsMatch = /([\d.]+\s*万?次播放)/.exec(aboutText);
    const views = viewsMatch ? clean(viewsMatch[1]) : "";
    const yearMatch = /(20\d{2})/.exec(date);
    let typeName = "";
    if (id.startsWith("/video/viewhd/")) typeName = "高清视频";
    else if (id.startsWith("/video/view/")) typeName = "91视频";
    else if (id.startsWith("/vod/view/")) typeName = "精品";
    else if (id.startsWith("/videos/view/")) typeName = "蝌蚪";
    return {
        vod_id: id,
        vod_name: name,
        vod_pic: poster,
        vod_year: yearMatch ? yearMatch[1] : "",
        vod_actor: author,
        vod_content: clean(descriptionRow && descriptionRow.content),
        vod_remarks: views || date,
        type_name: typeName,
        vod_play_from: "线路1",
        vod_play_url: "正片$" + id,
    };
}
export default class Jiuse91 extends Spider {
    init(extend) {
        this.options = {};
        if (typeof extend === "string" && extend.trim()) {
            try {
                this.options = JSON.parse(extend) || {};
            } catch (error) {
                this.options = {};
            }
        } else if (extend && typeof extend === "object") {
            this.options = extend;
        }
        this.site = normalizeSite(this.options.site);
        this.cookie = clean(this.options.cookie);
        this.headers = Object.assign({}, HEADERS);
        this.headers["Referer"] = this.site + "/";
        if (this.options.ua) this.headers["User-Agent"] = String(this.options.ua);
    }
    async requestPage(url) {
        const headers = Object.assign({}, this.headers);
        if (this.cookie) headers["Cookie"] = this.cookie;
        const response = await this.net.req(url, {
            method: "GET",
            headers: headers,
            timeout: REQUEST_TIMEOUT,
            callTimeout: REQUEST_TIMEOUT + 10000,
        });
        if (response.error) throw new Error(String(response.error));
        const code = Number(response.code) || 0;
        const content = typeof response.content === "string" ? response.content : String(response.content == null ? "" : response.content);
        return { code: code, content: content };
    }
    async requestHtml(url) {
        const page = await this.requestPage(url);
        if (page.code === 403) throw new Error("HTTP 403：站点要求 Cloudflare 验证，请在 ext.cookie 填写 cf_clearance 并设置匹配的 ext.ua");
        if (page.code < 200 || page.code >= 300) throw new Error("HTTP " + page.code);
        if (!page.content) throw new Error("空响应");
        return page.content;
    }
    async fetchPublishHosts() {
        const hosts = [];
        try {
            const response = await this.net.req(PUBLISH_JS, {
                method: "GET",
                headers: this.headers,
                timeout: REQUEST_TIMEOUT,
                callTimeout: REQUEST_TIMEOUT + 10000,
            });
            const body = response && !response.error && response.code >= 200 && response.code < 300
                ? String(response.content == null ? "" : response.content) : "";
            const re = /91pn\d+\.sbs/g;
            let match;
            while ((match = re.exec(body)) !== null) {
                const host = "https://www." + match[0];
                if (hosts.indexOf(host) < 0) hosts.push(host);
            }
        } catch (error) {
            // 发布页不可达时只用内置域名
        }
        return hosts.slice(0, 12);
    }
    async pickSite(bases) {
        for (const base of bases) {
            try {
                const page = await this.requestPage(base + "/");
                if (page.code >= 200 && page.code < 300 && page.content && page.content.indexOf("colVideoList") >= 0) return base;
            } catch (error) {
                // 试下一个候选域名
            }
        }
        return "";
    }
    async resolveSite() {
        if (this.activeSite) return this.activeSite;
        const bases = [];
        if (this.site) bases.push(this.site);
        if (SITE && bases.indexOf(SITE) < 0) bases.push(SITE);
        let found = await this.pickSite(bases);
        if (!found) {
            // 内置域名都不通时才去地址发布页取最新地址
            found = await this.pickSite(await this.fetchPublishHosts());
        }
        if (!found) throw new Error("没有可用的站点域名，请在 ext.site 填写可用地址");
        this.activeSite = found;
        this.site = found;
        this.headers["Referer"] = found + "/";
        return found;
    }
    categoryPath(typeId, pageNo) {
        if (typeId === "video") return pageNo > 1 ? "/video/category/hd/" + pageNo : "/video";
        if (typeId === "videos_latest") return "/videos/latest-updates/" + pageNo;
        if (typeId === "videos_top") return "/videos/top-rated/" + pageNo;
        if (typeId === "videos_popular") return "/videos/most-popular/" + pageNo;
        if (typeId === "vod") return "/vod" + (pageNo > 1 ? "?page=" + pageNo : "");
        if (VOD_CATEGORY_PATHS[typeId]) {
            return "/vod/" + encodeURIComponent(VOD_CATEGORY_PATHS[typeId]) + (pageNo > 1 ? "?page=" + pageNo : "");
        }
        return "";
    }
    async homeContent(filter) {
        const classes = CATEGORIES.map((item) => ({ type_id: item.id, type_name: item.name }));
        return filter ? { class: classes, filters: {} } : { class: classes };
    }
    async homeVideoContent() {
        const site = await this.resolveSite();
        const html = await this.requestHtml(site + "/");
        return { list: parseListing(site, html).list };
    }
    async categoryContent(tid, pg, filter, extend) {
        const typeId = String(tid == null ? "" : tid);
        const pageNo = Math.max(1, parseInt(pg, 10) || 1);
        const path = this.categoryPath(typeId, pageNo);
        if (!path) return page([], pageNo, PAGE_SIZE);
        const site = await this.resolveSite();
        const html = await this.requestHtml(site + path);
        const parsed = parseListing(site, html);
        return { list: parsed.list, page: pageNo, pagecount: parsed.pagecount, limit: PAGE_SIZE };
    }
    async searchContent(key, quick, pg = "1") {
        const keyword = clean(key);
        const pageNo = Math.max(1, parseInt(pg, 10) || 1);
        if (!keyword) return page([], pageNo, PAGE_SIZE);
        let path = "/search?keywords=" + encodeURIComponent(keyword);
        if (pageNo > 1) path += "&mode=author&page=" + pageNo;
        const site = await this.resolveSite();
        const response = await this.requestPage(site + path);
        if (response.code === 403) throw new Error("HTTP 403：站点要求 Cloudflare 验证，请在 ext.cookie 填写 cf_clearance 并设置匹配的 ext.ua");
        if (response.code === 404 && /没有找到|not\s*found/i.test(response.content)) {
            return { list: [], page: pageNo, pagecount: 1, limit: PAGE_SIZE };
        }
        if (response.code < 200 || response.code >= 300) throw new Error("HTTP " + response.code);
        if (!response.content) throw new Error("空响应");
        const parsed = parseListing(site, response.content);
        return { list: parsed.list, page: pageNo, pagecount: parsed.pagecount, limit: PAGE_SIZE };
    }
    async detailContent(ids) {
        const list = [];
        const values = Array.isArray(ids) ? ids : [ids];
        let firstError = null;
        const site = await this.resolveSite();
        for (const value of values) {
            const id = toPathId(value);
            if (!id || !DETAIL_PATH.test(id)) continue;
            try {
                const html = await this.requestHtml(site + id);
                const item = parseDetail(site, html, id);
                if (item) list.push(item);
                else if (!firstError) firstError = new Error("详情解析失败: " + id);
            } catch (error) {
                if (!firstError) firstError = error;
            }
        }
        if (!list.length) {
            if (firstError) throw firstError;
            return { list: [] };
        }
        return { list: list };
    }
    async playerContent(flag, id, vipFlags) {
        const target = toPathId(id);
        if (!target || !DETAIL_PATH.test(target)) return { parse: 0, jx: 0, msg: "无效播放地址" };
        const site = await this.resolveSite();
        const html = await this.requestHtml(site + target);
        const result = htmlQuery(html, {
            queries: {
                video: { selector: "video#video-play", maxRows: 1, fields: { src: { attribute: "data-src" } } },
                source: { selector: "video#video-play source", maxRows: 1, fields: { src: { attribute: "src" } } },
            },
        });
        const videoRow = Array.isArray(result.video) && result.video.length ? result.video[0] : null;
        const sourceRow = Array.isArray(result.source) && result.source.length ? result.source[0] : null;
        const url = normalizeUrl(site, (videoRow && videoRow.src) || (sourceRow && sourceRow.src));
        if (!url) return { parse: 0, jx: 0, msg: "未找到播放地址" };
        return {
            parse: 0,
            jx: 0,
            url: url,
            header: {
                "User-Agent": this.headers["User-Agent"],
                "Referer": site + "/",
            },
        };
    }
}
