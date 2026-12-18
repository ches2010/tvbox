// FongMi / OK影视 / 影视仓 QuickJS Spider
// 目标站点：https://www.redtube.com/
// 列表/搜索使用 RedTube 公开 API（api.redtube.com）的 Videos.searchVideos，
// 详情页解析 www.redtube.com/<id> 中的 mediaDefinition / sources / m3u8。
// 若 API 不可用，列表退化为解析站点 HTML 中的视频链接；不绕过登录、付费或版权保护。

import { Spider, htmlQuery } from "catvod";

const DEFAULT_SITE = "https://www.redtube.com";
const API_HOST = "https://api.redtube.com";
const REQUEST_TIMEOUT = 15000;
const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";
const PAGE_SIZE = 20;

const CLASSES = [
    { type_id: "hot", type_name: "热门", category: "", ordering: "mostviewed", period: "alltime" },
    { type_id: "new", type_name: "最新", category: "", ordering: "newest", period: "alltime" },
    { type_id: "rating", type_name: "评分", category: "", ordering: "rating", period: "alltime" },
    { type_id: "amateur", type_name: "Amateur", category: "Amateur", ordering: "newest", period: "alltime" },
    { type_id: "anal", type_name: "Anal", category: "Anal", ordering: "newest", period: "alltime" },
    { type_id: "asian", type_name: "Asian", category: "Asian", ordering: "newest", period: "alltime" },
    { type_id: "bigtits", type_name: "Big Tits", category: "Big Tits", ordering: "newest", period: "alltime" },
    { type_id: "blonde", type_name: "Blonde", category: "Blonde", ordering: "newest", period: "alltime" },
    { type_id: "brunette", type_name: "Brunette", category: "Brunette", ordering: "newest", period: "alltime" },
    { type_id: "ebony", type_name: "Ebony", category: "Ebony", ordering: "newest", period: "alltime" },
    { type_id: "latina", type_name: "Latina", category: "Latina", ordering: "newest", period: "alltime" },
    { type_id: "lesbian", type_name: "Lesbian", category: "Lesbian", ordering: "newest", period: "alltime" },
    { type_id: "mature", type_name: "Mature", category: "Mature", ordering: "newest", period: "alltime" },
    { type_id: "milf", type_name: "MILF", category: "MILF", ordering: "newest", period: "alltime" },
    { type_id: "pornstar", type_name: "Pornstar", category: "Pornstar", ordering: "newest", period: "alltime" },
    { type_id: "squirt", type_name: "Squirt", category: "Squirt", ordering: "newest", period: "alltime" },
    { type_id: "teen", type_name: "Teen", category: "Teen", ordering: "newest", period: "alltime" },
    { type_id: "threesome", type_name: "Threesome", category: "Threesome", ordering: "newest", period: "alltime" },
];

function clean(value) {
    return String(value == null ? "" : value).replace(/\s+/g, " ").trim();
}

function decodeEntities(value) {
    return String(value == null ? "" : value)
        .replace(/&#(\d+);/g, function (all, number) {
            const code = parseInt(number, 10);
            return code > 0 ? String.fromCharCode(code) : all;
        })
        .replace(/&#x([0-9a-f]+);/gi, function (all, number) {
            const code = parseInt(number, 16);
            return code > 0 ? String.fromCharCode(code) : all;
        })
        .replace(/&amp;/g, "&")
        .replace(/&quot;/g, '"')
        .replace(/&#039;/g, "'")
        .replace(/&apos;/g, "'")
        .replace(/&lt;/g, "<")
        .replace(/&gt;/g, ">")
        .replace(/&nbsp;/g, " ");
}

function stripSite(value) {
    let site = clean(value).replace(/\/+$/, "");
    if (!/^https?:\/\//i.test(site)) site = "https://" + site;
    return site.replace(/\/+$/, "");
}

function absoluteUrl(value, site) {
    const url = clean(decodeEntities(value));
    if (!url) return "";
    if (/^https?:\/\//i.test(url)) return url;
    if (url.startsWith("//")) return "https:" + url;
    if (url.startsWith("/")) return site + url;
    return site + "/" + url;
}

function toPath(value) {
    const text = clean(value);
    if (!text) return "";
    const match = /^https?:\/\/[^/]+(\/.*)$/i.exec(text);
    if (match) return match[1];
    return text.startsWith("/") ? text : "";
}

function formatDuration(value) {
    const text = clean(value);
    if (!text) return "";
    if (/^\d+$/.test(text)) {
        const seconds = parseInt(text, 10);
        if (!Number.isFinite(seconds)) return "";
        const minutes = Math.floor(seconds / 60);
        const rest = seconds % 60;
        return (minutes < 10 ? "0" : "") + minutes + ":" + (rest < 10 ? "0" : "") + rest;
    }
    return text;
}

function parseCount(root) {
    const total = parseInt(clean(root && (root.count || root.total || root.total_count)), 10);
    return Number.isFinite(total) ? total : 0;
}

function videoId(value) {
    const text = clean(value);
    const match = /(?:^|\/|=)(\d+)(?:\/|$|\?)/.exec(text);
    return match ? match[1] : "";
}

function parseApiVideo(item) {
    const v = item && item.video ? item.video : item;
    if (!v) return null;
    const id = clean(v.video_id || v.id || videoId(v.url));
    if (!id) return null;
    const title = clean(decodeEntities(v.title || ""));
    if (!title) return null;
    const thumb = absoluteUrl(v.thumb || v.default_thumb || v.thumbnail || "", DEFAULT_SITE);
    const duration = formatDuration(v.duration || "");
    return {
        vod_id: id,
        vod_name: title,
        vod_pic: thumb,
        vod_remarks: duration,
        _embed: clean(v.embed_url || ""),
    };
}

function parseApiList(text) {
    let root;
    try {
        root = JSON.parse(String(text || ""));
    } catch (error) {
        return { list: [], count: 0, error: "invalid json" };
    }
    const rows = Array.isArray(root && root.videos) ? root.videos : [];
    const list = [];
    const seen = new Set();
    for (const row of rows) {
        const item = parseApiVideo(row);
        if (!item || seen.has(item.vod_id)) continue;
        seen.add(item.vod_id);
        delete item._embed;
        list.push(item);
    }
    return { list: list, count: parseCount(root), error: "" };
}

function stripLinkTags(html) {
    return String(html || "").replace(/<a\b[^>]*>[\s\S]*?<\/a>/gi, "");
}

function unescapeText(value) {
    return String(value == null ? "" : value)
        .replace(/\\\//g, "/")
        .replace(/\\u002F/gi, "/")
        .replace(/\\u0026/gi, "&")
        .replace(/&amp;/g, "&");
}

function addStream(list, seen, value) {
    let url = clean(value);
    if (!url) return;
    url = unescapeText(url).replace(/^["']|["']$/g, "");
    if (!/^https?:\/\//i.test(url)) url = "https:" + url;
    if (!/\.(m3u8|mp4)(?:\?|$)/i.test(url)) return;
    if (/doubleclick|googlesyndication|googleadservices|popads/i.test(url)) return;
    if (seen.has(url)) return;
    seen.add(url);
    list.push(url);
}

function parseJsonMaybe(text) {
    try {
        return JSON.parse(String(text || ""));
    } catch (error) {
        return null;
    }
}

function extractStreams(html) {
    const raw = String(html || "");
    const text = unescapeText(raw);
    const list = [];
    const seen = new Set();

    // mediaDefinition: [{ format, quality, videoUrl }]
    let match = /mediaDefinition["']?\s*:\s*(\[[\s\S]*?\])\s*[,}]/i.exec(text);
    if (match) {
        const data = parseJsonMaybe(match[1]);
        if (Array.isArray(data)) {
            for (const item of data) {
                if (!item) continue;
                const url = item.videoUrl || item.video_url || item.url;
                addStream(list, seen, url);
            }
        }
    }

    // sources: { hls: "...", 720: "...", ... }
    match = /\bsources\s*:\s*(\{[\s\S]*?\})\s*[,}]/i.exec(text);
    if (match) {
        const data = parseJsonMaybe(match[1]);
        if (data && typeof data === "object") {
            const values = [];
            for (const key of Object.keys(data)) values.push(data[key]);
            for (const value of values) {
                if (typeof value === "string") addStream(list, seen, value);
            }
        }
    }

    // 页面中直接出现的 master.m3u8 / mp4
    const patterns = [
        /https?:\/\/[^"'\\\s<>]+\.m3u8(?:\?[^"'\\\s<>]*)?/gi,
        /https?:\/\/[^"'\\\s<>]+\.mp4(?:\?[^"'\\\s<>]*)?/gi,
    ];
    // 只去掉 <a> 标签，保留脚本中的源；避免把标签生成的视频 URL 当播放地址。
    const stripped = stripLinkTags(text);
    for (const re of patterns) {
        let m;
        while ((m = re.exec(stripped)) !== null) addStream(list, seen, m[0]);
    }

    // master 优先
    list.sort(function (a, b) {
        const am = /master\.m3u8/i.test(a) ? 0 : 1;
        const bm = /master\.m3u8/i.test(b) ? 0 : 1;
        return am - bm;
    });
    return list;
}

function parseHtmlList(html, site) {
    const result = htmlQuery(html, {
        queries: {
            links: {
                selector: "a[href]",
                maxRows: 500,
                fields: {
                    href: { attribute: "href" },
                    title: { attribute: "title" },
                    text: {},
                    img: { selector: "img", attribute: "data-src" },
                    img2: { selector: "img", attribute: "src" },
                    alt: { selector: "img", attribute: "alt" },
                },
            },
        },
    });
    const rows = Array.isArray(result.links) ? result.links : [];
    const output = [];
    const seen = new Set();
    for (const row of rows) {
        const path = toPath(row.href);
        const idMatch = /^\/(\d+)(?:\/|$)/.exec(path) || /^\/video\/(\d+)(?:\/|$)/.exec(path);
        if (!idMatch) continue;
        const id = idMatch[1];
        if (seen.has(id)) continue;
        const title = clean(decodeEntities(row.title)) || clean(decodeEntities(row.alt)) || clean(decodeEntities(row.text));
        if (!title) continue;
        const pic = absoluteUrl(row.img, site) || absoluteUrl(row.img2, site);
        seen.add(id);
        output.push({ vod_id: id, vod_name: title, vod_pic: pic, vod_remarks: "" });
    }
    return output;
}

class RedTube extends Spider {
    constructor() {
        super();
        this.site = DEFAULT_SITE;
        this.api = API_HOST;
    }

    init(ext) {
        let config = {};
        if (ext && typeof ext === "object") {
            config = ext;
        } else if (typeof ext === "string" && ext.trim()) {
            try {
                config = JSON.parse(ext);
            } catch (error) {
                config = {};
            }
        }
        if (config.site) this.site = stripSite(config.site);
        if (config.api) this.api = stripSite(config.api);
    }

    headers(referer, json) {
        const out = {
            "User-Agent": UA,
            "Accept": json ? "application/json,text/plain,*/*" : "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8",
            "Referer": referer || (this.site + "/"),
        };
        return out;
    }

    async getText(url, json) {
        try {
            const response = await this.net.req(url, {
                headers: this.headers(json ? (this.site + "/") : (this.site + "/"), json),
                timeout: REQUEST_TIMEOUT,
                callTimeout: REQUEST_TIMEOUT + 15000,
            });
            if (!response || response.error) return { code: 0, text: "", error: String((response && response.error) || "network") };
            return { code: response.code, text: String(response.content == null ? "" : response.content), error: "" };
        } catch (error) {
            return { code: 0, text: "", error: String(error) };
        }
    }

    apiUrl(method, params) {
        let url = this.api + "/?data=redtube." + method + "&output=json";
        for (const key of Object.keys(params || {})) {
            const value = params[key];
            if (value === "" || value == null) continue;
            url += "&" + encodeURIComponent(key) + "=" + encodeURIComponent(String(value));
        }
        return url;
    }

    async apiList(params) {
        const result = await this.getText(this.apiUrl("Videos.searchVideos", params), true);
        if (result.code < 200 || result.code >= 300) return { list: [], count: 0, error: result.error || ("HTTP " + result.code) };
        const parsed = parseApiList(result.text);
        if (parsed.error) return { list: [], count: 0, error: parsed.error };
        return parsed;
    }

    async listFor(type, page, keyword) {
        const current = Math.max(1, parseInt(page, 10) || 1);
        const typeId = clean(type) || "hot";
        let category = "";
        let ordering = "newest";
        let period = "alltime";
        for (const item of CLASSES) {
            if (item.type_id === typeId) {
                category = item.category;
                ordering = item.ordering;
                period = item.period;
                break;
            }
        }
        const params = {
            page: current,
            ordering: ordering,
            period: period,
        };
        if (keyword) params.search = clean(keyword);
        else if (category) params.category = category;
        else if (typeId === "hot") params.ordering = "mostviewed";

        let result = await this.apiList(params);
        // 空 search 在某些 API 版本会报 1003；用热门词回退一次。
        if (!result.list.length && !keyword && !category) {
            const retry = { page: current, ordering: ordering, period: period, search: "hot" };
            result = await this.apiList(retry);
        }
        if (result.list.length) return result;

        // API 不可用或返回空时，退化为站点 HTML 列表解析。
        let htmlPath = keyword
            ? "/?search=" + encodeURIComponent(clean(keyword))
            : (category ? "/category/" + encodeURIComponent(category.toLowerCase()).replace(/%20/g, "-") : "/");
        if (current > 1) {
            if (keyword) {
                htmlPath = "/page/" + current + "/?search=" + encodeURIComponent(clean(keyword));
            } else if (category) {
                htmlPath = "/category/" + encodeURIComponent(category.toLowerCase()).replace(/%20/g, "-")
                    + "/page/" + current + "/";
            } else {
                htmlPath = "/page/" + current + "/";
            }
        }
        const html = await this.getText(this.site + htmlPath, false);
        const list = html && html.code >= 200 && html.code < 300 ? parseHtmlList(html.text, this.site) : [];
        return { list: list, count: list.length, error: result.error || "" };
    }

    homeContent(filter) {
        const classes = CLASSES.map(function (item) {
            return { type_id: item.type_id, type_name: item.type_name };
        });
        return filter ? { class: classes, filters: {} } : { class: classes };
    }

    async homeVideoContent() {
        try {
            const result = await this.listFor("hot", 1, "");
            return { list: result.list };
        } catch (error) {
            return { list: [] };
        }
    }

    async categoryContent(type, page, filter, extend) {
        const current = Math.max(1, parseInt(page, 10) || 1);
        let result;
        try {
            result = await this.listFor(type, current, "");
        } catch (error) {
            result = { list: [], count: 0 };
        }
        const pagecount = result.count > 0 ? Math.max(1, Math.ceil(result.count / PAGE_SIZE)) : 1;
        return {
            page: current,
            pagecount: pagecount,
            limit: PAGE_SIZE,
            total: result.count || 0,
            list: result.list,
        };
    }

    async searchContent(keyword, quick, page) {
        const current = Math.max(1, parseInt(page, 10) || 1);
        const key = clean(keyword);
        if (!key) return { page: current, pagecount: 1, limit: PAGE_SIZE, total: 0, list: [] };
        let result;
        try {
            result = await this.listFor("", current, key);
        } catch (error) {
            result = { list: [], count: 0 };
        }
        const pagecount = result.count > 0 ? Math.max(1, Math.ceil(result.count / PAGE_SIZE)) : 1;
        return {
            page: current,
            pagecount: pagecount,
            limit: PAGE_SIZE,
            total: result.count || 0,
            list: result.list,
        };
    }

    async detailContent(ids) {
        const raw = clean(Array.isArray(ids) ? ids[0] : ids);
        const id = videoId(raw) || clean(raw);
        if (!/^\d+$/.test(id)) return { list: [], msg: "缺少视频 ID" };
        const pageUrl = this.site + "/" + id;

        let v = null;
        try {
            const apiResult = await this.getText(this.apiUrl("Videos.getVideoById", { video_id: id }), true);
            if (apiResult.code >= 200 && apiResult.code < 300) {
                const parsed = parseJsonMaybe(apiResult.text);
                const video = parsed && parsed.video ? parsed.video : parsed;
                v = parseApiVideo(video);
            }
        } catch (error) {
            v = null;
        }

        const htmlResult = await this.getText(pageUrl, false);
        const html = htmlResult.code >= 200 && htmlResult.code < 300 ? htmlResult.text : "";
        const streams = extractStreams(html);
        const embedUrl = "https://embed.redtube.com/?id=" + encodeURIComponent(id);

        let title = v ? v.vod_name : "";
        let desc = "";
        let pic = v ? v.vod_pic : "";
        if (html) {
            const meta = htmlQuery(html, {
                queries: {
                    title: { selector: "meta[property='og:title']", maxRows: 1, fields: { content: { attribute: "content" } } },
                    desc: { selector: "meta[name='description']", maxRows: 1, fields: { content: { attribute: "content" } } },
                    pic: { selector: "meta[property='og:image']", maxRows: 1, fields: { content: { attribute: "content" } } },
                },
            });
            const tr = (Array.isArray(meta.title) && meta.title[0]) || {};
            const dr = (Array.isArray(meta.desc) && meta.desc[0]) || {};
            const pr = (Array.isArray(meta.pic) && meta.pic[0]) || {};
            title = title || clean(decodeEntities(tr.content));
            desc = clean(decodeEntities(dr.content));
            pic = pic || absoluteUrl(pr.content, this.site);
        }
        if (!title) title = "RedTube " + id;

        const parts = [];
        for (let i = 0; i < streams.length; i++) parts.push("线路" + (i + 1) + "$" + streams[i]);
        if (!parts.length) parts.push("解析$" + embedUrl);

        return {
            list: [{
                vod_id: id,
                vod_name: title,
                vod_pic: pic,
                vod_content: desc,
                vod_play_from: "RedTube",
                vod_play_url: parts.join("#"),
            }],
        };
    }

    async playerContent(flag, id, vipFlags) {
        const url = unescapeText(id);
        if (/^https?:\/\//i.test(url) && /\.(m3u8|mp4)(?:\?|$)/i.test(url)) {
            return {
                parse: 0,
                jx: 0,
                url: url,
                header: { "User-Agent": UA, "Referer": this.site + "/" },
            };
        }
        if (/^https?:\/\//i.test(url)) {
            return {
                parse: 1,
                jx: 1,
                url: url,
                header: { "User-Agent": UA, "Referer": this.site + "/" },
            };
        }
        return { parse: 0, jx: 0, url: "", msg: "无效播放地址" };
    }
}

export default class RedTubeSpider extends RedTube {}
