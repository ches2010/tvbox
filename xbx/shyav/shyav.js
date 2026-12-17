// FongMi / OK影视 / 影视仓 QuickJS Spider
// 目标站点：https://shyav.com/?lang=cn
// 站点为 PHP 视频站：列表/分类/搜索为 HTML；详情页通过 /api/sign-video.php
// 用 PHPSESSID + csrf 换取带时效签名的 MP4 地址。
// 仅解析站点公开页面；内容与版权归原站点及权利人所有。

import { Spider, htmlQuery } from "catvod";

const DEFAULT_SITE = "https://shyav.com";
const DEFAULT_LANG = "cn";
const PAGE_SIZE = 35;
const REQUEST_TIMEOUT = 30000;
const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";

const CLASSES = [
    { type_id: "latest", type_name: "最新" },
    { type_id: "vip", type_name: "KVIP" },
    { type_id: "jvip", type_name: "JVIP" },
    { type_id: "jav", type_name: "JAV" },
    { type_id: "korean-porn", type_name: "KOREAN PORN" },
    { type_id: "korean-bj", type_name: "KOREAN BJ" },
    { type_id: "voyeur-jp", type_name: "VOYEUR JP" },
    { type_id: "myfans", type_name: "MYFANS" },
];

const CATEGORY_SLUGS = {
    vip: "vip",
    jvip: "jvip",
    jav: "jav",
    "korean-porn": "korean-porn",
    "korean-bj": "korean-bj",
    "voyeur-jp": "voyeur-jp",
    myfans: "myfans",
};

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

function absoluteUrl(value, site) {
    const url = clean(value);
    if (!url || /^data:/i.test(url) || url === "0") return "";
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

function isVideoId(path) {
    return /\/video\.php\?/i.test(String(path || "")) && /(?:^|[?&])slug=/i.test(String(path || ""));
}

function videoNameFromPath(path) {
    const match = /[?&]slug=([^&]+)/i.exec(String(path || ""));
    if (!match) return "";
    try {
        return decodeURIComponent(match[1].replace(/\+/g, " "));
    } catch (error) {
        return match[1].replace(/\+/g, " ");
    }
}

function screenshotUrl(value, site) {
    const raw = decodeEntities(value);
    if (!raw || /^data:/i.test(raw) || raw === "0") return "";
    try {
        const list = JSON.parse(raw);
        if (Array.isArray(list)) {
            for (const item of list) {
                if (typeof item === "string" && /^https?:\/\//i.test(item)) return item;
            }
        }
    } catch (error) {
        // 不是 JSON，继续用正则。
    }
    const match = /https?:\/\/[^"'\\\s]+/i.exec(raw);
    return match ? match[0] : "";
}

function parsePageCount(html, perPage) {
    const totalMatch = /([\d,]+)\s*个视频/.exec(html);
    if (totalMatch && perPage > 0) {
        const total = parseInt(totalMatch[1].replace(/,/g, ""), 10);
        if (Number.isFinite(total) && total > 0) return Math.ceil(total / perPage);
    }

    const result = htmlQuery(html, {
        queries: {
            pager: {
                selector: "nav.pagination a, .pagination a",
                maxRows: 300,
                fields: { href: { attribute: "href" }, text: {} },
            },
        },
    });

    let max = 0;
    const rows = Array.isArray(result.pager) ? result.pager : [];
    for (const row of rows) {
        const text = clean(row.text);
        if (/^\d+$/.test(text)) {
            const value = parseInt(text, 10);
            if (Number.isFinite(value) && value > max) max = value;
        }
        const href = String(row.href || "");
        const match = /[?&]page=(\d+)/i.exec(href);
        if (match) {
            const value = parseInt(match[1], 10);
            if (Number.isFinite(value) && value > max) max = value;
        }
    }
    return max > 0 ? max : 1;
}

function parseList(html, site) {
    const result = htmlQuery(html, {
        queries: {
            cards: {
                selector: "a.card",
                maxRows: 300,
                fields: {
                    href: { attribute: "href" },
                    title: { selector: "strong" },
                    alt: { selector: "img", attribute: "alt" },
                    fallbacks: { selector: "img", attribute: "data-screenshot-fallbacks" },
                    pic: { selector: "img", attribute: "data-src" },
                    src: { selector: "img", attribute: "src" },
                    duration: { selector: ".duration" },
                    meta: { selector: ".meta" },
                },
            },
        },
    });

    const rows = Array.isArray(result.cards) ? result.cards : [];
    const output = [];
    const seen = new Set();
    for (const row of rows) {
        const path = toPath(row.href);
        if (!isVideoId(path) || seen.has(path)) continue;

        let name = clean(decodeEntities(row.title));
        if (!name) name = clean(decodeEntities(row.alt));
        if (!name) name = videoNameFromPath(path);
        if (!name) continue;

        const pic = screenshotUrl(row.fallbacks, site)
            || absoluteUrl(row.pic, site)
            || absoluteUrl(row.src, site);
        const duration = clean(decodeEntities(row.duration));

        seen.add(path);
        output.push({
            vod_id: path,
            vod_name: name,
            vod_pic: pic,
            vod_remarks: duration,
        });
    }
    return output;
}

function headerValue(headers, name) {
    if (!headers) return "";
    const target = String(name || "").toLowerCase();
    if (typeof headers.get === "function") {
        const value = headers.get(name);
        if (value != null) return String(value);
    }
    if (Array.isArray(headers)) {
        for (const item of headers) {
            if (Array.isArray(item) && String(item[0] || "").toLowerCase() === target) return String(item[1] || "");
        }
        return "";
    }
    for (const key in headers) {
        if (String(key).toLowerCase() !== target) continue;
        const value = headers[key];
        return Array.isArray(value) ? value.join("; ") : String(value == null ? "" : value);
    }
    return "";
}

function extractSession(headers) {
    const raw = headerValue(headers, "set-cookie");
    const match = /(?:^|[,;]\s*)PHPSESSID=([^;,\s]+)/i.exec(raw);
    return match ? "PHPSESSID=" + match[1] : "";
}

function parseDuration(html) {
    const result = htmlQuery(html, {
        queries: {
            rows: {
                selector: ".detail-row",
                maxRows: 40,
                fields: {
                    label: { selector: ".detail-label" },
                    value: { selector: ".detail-value" },
                },
            },
        },
    });
    const rows = Array.isArray(result.rows) ? result.rows : [];
    for (const row of rows) {
        if (clean(decodeEntities(row.label)).indexOf("时长") >= 0) {
            return clean(decodeEntities(row.value));
        }
    }
    return "";
}

function posterFromId(videoId) {
    const id = String(videoId || "").replace(/\D/g, "");
    if (!id) return "";
    const bucket = Math.floor(parseInt(id, 10) / 1000) * 1000;
    return "https://assets6.cdnhop.com/contents/videos_screenshots/" + bucket + "/" + id + "/preview.jpg";
}

export default class ShyAV extends Spider {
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
        let site = clean(this.options.site) || DEFAULT_SITE;
        site = site.replace(/\/+$/, "");
        this.site = /^https?:\/\//i.test(site) ? site : "https://" + site;
        this.lang = clean(this.options.lang) || DEFAULT_LANG;
        this.ua = clean(this.options.ua) || UA;
        this.cookie = clean(this.options.cookie) || "";
    }

    headers(referer, extra) {
        const headers = {
            "User-Agent": this.ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8,ja;q=0.7,ko;q=0.6",
            "Referer": referer || (this.site + "/"),
        };
        if (this.cookie) headers.Cookie = this.cookie;
        if (extra) Object.assign(headers, extra);
        return headers;
    }

    async fetchHtml(url, referer) {
        const response = await this.net.req(url, {
            headers: this.headers(referer),
            timeout: REQUEST_TIMEOUT,
            callTimeout: REQUEST_TIMEOUT + 15000,
        });
        if (response.error) throw new Error(String(response.error));
        const session = extractSession(response.headers);
        if (session) this.cookie = session;
        const code = response.code;
        if (code === 404) return "";
        if (code < 200 || code >= 300) throw new Error("HTTP " + code);
        return String(response.content == null ? "" : response.content);
    }

    async postJson(url, data, referer, extra) {
        const payload = JSON.stringify(data);
        const headers = this.headers(referer, Object.assign({
            "Content-Type": "application/json",
            "Accept": "application/json, text/plain, */*",
            "Origin": this.site,
        }, extra || {}));
        const attempts = [
            { method: "POST", body: payload },
            { method: "POST", data: payload },
            { method: "POST", post: true, body: payload },
        ];
        let last = null;
        for (const attempt of attempts) {
            const response = await this.net.req(url, Object.assign({
                headers: headers,
                timeout: REQUEST_TIMEOUT,
                callTimeout: REQUEST_TIMEOUT + 15000,
            }, attempt));
            last = response;
            const session = extractSession(response.headers);
            if (session) this.cookie = session;
            if (response.error) continue;
            if (response.code >= 200 && response.code < 300) return response;
        }
        return last;
    }

    async homeContent(filter) {
        const classes = CLASSES.map(function (item) {
            return { type_id: item.type_id, type_name: item.type_name };
        });
        return filter ? { class: classes, filters: {} } : { class: classes };
    }

    async homeVideoContent() {
        try {
            const html = await this.fetchHtml(this.site + "/?lang=" + encodeURIComponent(this.lang));
            return { list: parseList(html, this.site) };
        } catch (error) {
            return { list: [] };
        }
    }

    categoryUrl(type, page) {
        const p = Math.max(1, parseInt(page, 10) || 1);
        if (type === "latest") {
            return p > 1
                ? this.site + "/index.php?page=" + p + "&lang=" + encodeURIComponent(this.lang)
                : this.site + "/?lang=" + encodeURIComponent(this.lang);
        }
        const slug = CATEGORY_SLUGS[type];
        if (!slug) return "";
        if (p <= 1) {
            return this.site + "/category.php?slug=" + encodeURIComponent(slug) + "&lang=" + encodeURIComponent(this.lang);
        }
        return this.site + "/category.php?slug=" + encodeURIComponent(slug)
            + "&sort=latest&per_page=" + PAGE_SIZE + "&page=" + p + "&lang=" + encodeURIComponent(this.lang);
    }

    async categoryContent(tid, pg) {
        const typeId = String(tid == null ? "" : tid);
        const page = Math.max(1, parseInt(pg, 10) || 1);
        const url = this.categoryUrl(typeId, page);
        if (!url) return { list: [], page: page, pagecount: 1, limit: PAGE_SIZE };
        try {
            const html = await this.fetchHtml(url);
            return {
                list: parseList(html, this.site),
                page: page,
                pagecount: parsePageCount(html, PAGE_SIZE),
                limit: PAGE_SIZE,
            };
        } catch (error) {
            return { list: [], page: page, pagecount: 1, limit: PAGE_SIZE };
        }
    }

    searchUrl(keyword, page) {
        const p = Math.max(1, parseInt(page, 10) || 1);
        let url = this.site + "/search.php?q=" + encodeURIComponent(keyword) + "&lang=" + encodeURIComponent(this.lang);
        if (p > 1) url += "&page=" + p;
        return url;
    }

    async searchContent(key, quick, pg) {
        const keyword = clean(key);
        if (!keyword) return { list: [], page: 1, pagecount: 1, limit: PAGE_SIZE };
        const page = Math.max(1, parseInt(pg, 10) || 1);
        try {
            const html = await this.fetchHtml(this.searchUrl(keyword, page));
            return {
                list: parseList(html, this.site),
                page: page,
                pagecount: parsePageCount(html, 36),
                limit: PAGE_SIZE,
            };
        } catch (error) {
            return { list: [], page: page, pagecount: 1, limit: PAGE_SIZE };
        }
    }

    async detailContent(ids) {
        const values = Array.isArray(ids) ? ids : [ids];
        const list = [];
        for (const value of values) {
            const path = toPath(value);
            if (!path || !isVideoId(path)) continue;
            const detailUrl = this.site + path;
            try {
                const html = await this.fetchHtml(detailUrl, this.site + "/");
                if (!html) continue;

                const signMatch = /video_id\s*:\s*(\d+)\s*,\s*csrf\s*:\s*["']([^"']+)["']/i.exec(html);
                if (!signMatch) continue;

                const result = htmlQuery(html, {
                    queries: {
                        title: { selector: ".title-value", maxRows: 1, fields: { text: {} } },
                        h1: { selector: "h1", maxRows: 1, fields: { text: {} } },
                        titleTag: { selector: "title", maxRows: 1, fields: { text: {} } },
                        chips: { selector: ".category-chip", maxRows: 20, fields: { text: {} } },
                    },
                });
                const titleRow = Array.isArray(result.title) && result.title.length ? result.title[0] : null;
                const h1Row = Array.isArray(result.h1) && result.h1.length ? result.h1[0] : null;
                const titleTag = Array.isArray(result.titleTag) && result.titleTag.length ? result.titleTag[0] : null;
                let title = clean(decodeEntities((titleRow && titleRow.text) || (h1Row && h1Row.text) || (titleTag && titleTag.text)));
                title = title.replace(/\s*[-|]\s*BunnyXXX.*$/i, "").trim();
                if (!title) title = videoNameFromPath(path);
                if (!title) continue;

                const signResponse = await this.postJson(
                    this.site + "/api/sign-video.php",
                    { video_id: parseInt(signMatch[1], 10), csrf: signMatch[2] },
                    detailUrl
                );
                if (!signResponse || signResponse.error || signResponse.code < 200 || signResponse.code >= 300) continue;

                let signed;
                try {
                    signed = JSON.parse(String(signResponse.content || "{}"));
                } catch (error) {
                    continue;
                }
                if (!signed.ok || !signed.url) continue;

                const chips = Array.isArray(result.chips) ? result.chips : [];
                const categories = chips.map(function (row) { return clean(decodeEntities(row.text)); }).filter(Boolean);
                const duration = parseDuration(html);
                const slugIdMatch = /-(\d+)(?:&|$)/.exec(path);
                const poster = posterFromId(slugIdMatch ? slugIdMatch[1] : signMatch[1]);

                list.push({
                    vod_id: path,
                    vod_name: title,
                    vod_pic: poster,
                    vod_year: "",
                    vod_area: "",
                    vod_actor: "",
                    vod_content: categories.length ? "分类：" + categories.join(" / ") : title,
                    vod_remarks: duration,
                    type_name: "ShyAV",
                    vod_play_from: "ShyAV",
                    vod_play_url: "正片$" + clean(signed.url),
                });
            } catch (error) {
                // 单个条目失败不影响同批其他条目。
            }
        }
        if (!list.length) return { list: [], msg: "签名接口未返回可播放地址" };
        return { list: list };
    }

    playerContent(flag, id) {
        const url = clean(id);
        if (!/^https?:\/\//i.test(url)) return { parse: 0, jx: 0, msg: "无效播放地址" };
        return {
            parse: 0,
            jx: 0,
            url: url,
            header: {
                "User-Agent": this.ua,
                "Referer": this.site + "/",
            },
        };
    }
}
