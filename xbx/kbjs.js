// FongMi / OK影视 / 影视仓 QuickJS Spider
// 目标站点：https://k4.kbjsvip.win/（WordPress RetroTube / WP-Script）
// 仅实现公开页面解析；站内内容与版权归原站点所有。
import { Spider, htmlQuery, page } from "catvod";
const SITE = "https://k4.kbjsvip.win";
const PAGE_SIZE = 20;
const REQUEST_TIMEOUT = 20000;
const RETRY_STATUS = [429, 500, 502, 503];
const HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9",
};
const CATEGORIES = [
    { id: "korean-bj", name: "KOREAN BJ" },
    { id: "sns", name: "SNS" },
    { id: "vip", name: "VIP" },
    { id: "movie-sex-scene", name: "Movie Sex Scene" },
    { id: "svip", name: "SVIP" },
];
const SORTS = [
    { n: "最新", v: "latest" },
    { n: "最长", v: "longest" },
    { n: "最热", v: "popular" },
    { n: "随机", v: "random" },
];
function clean(value) {
    return String(value == null ? "" : value).replace(/\s+/g, " ").trim();
}
function parsePositiveInt(value, fallback) {
    const number = parseInt(value, 10);
    return Number.isFinite(number) && number > 0 ? number : fallback;
}
function normalizeSite(value) {
    const site = clean(value).replace(/\/+$/, "");
    if (!site) return SITE;
    if (!/^https?:\/\//i.test(site)) throw new Error("ext.site 必须以 http:// 或 https:// 开头");
    return site;
}
function decodeEntities(value) {
    return String(value == null ? "" : value)
        .replace(/&amp;/gi, "&")
        .replace(/&#0*38;/gi, "&")
        .replace(/&quot;/gi, '"')
        .replace(/&#0*39;/gi, "'");
}
function resolveUrl(site, value) {
    let raw = decodeEntities(clean(value));
    if (!raw) return "";
    if (raw.startsWith("//")) return "https:" + raw;
    if (/^https?:\/\//i.test(raw)) return raw;
    if (raw.startsWith("/")) return site + raw;
    return "";
}
function toVodId(site, href) {
    let raw = decodeEntities(clean(href));
    if (!raw) return "";
    raw = raw.replace(/#.*$/, "");
    if (raw.startsWith("//")) raw = "https:" + raw;
    if (/^https?:\/\//i.test(raw)) {
        const origin = /^(https?:\/\/[^/]+)/i.exec(raw)[1];
        if (origin.toLowerCase() !== site.toLowerCase()) return raw;
        raw = raw.slice(origin.length) || "/";
    }
    if (!raw || raw === "/" || raw.startsWith("/?")) return "";
    return raw.startsWith("/") ? raw : "/" + raw;
}
function toAbsoluteUrl(site, value) {
    const raw = decodeEntities(clean(value));
    if (!raw) return "";
    if (raw.startsWith("//")) return "https:" + raw;
    if (/^https?:\/\//i.test(raw)) return raw;
    return site + (raw.startsWith("/") ? raw : "/" + raw);
}
function normalizeSort(value) {
    const raw = clean(value);
    for (const item of SORTS) {
        if (item.v === raw) return raw;
    }
    return "";
}
function parseListing(site, html) {
    const result = htmlQuery(html, {
        queries: {
            heading: {
                selector: "main h1.widget-title",
                maxRows: 1,
                fields: { text: {} },
            },
            items: {
                selector: "main#main article.loop-video",
                maxRows: 1024,
                fields: {
                    href: { selector: "a", attribute: "href" },
                    title: { selector: "a", attribute: "title" },
                    alt: { selector: "img.video-main-thumb", attribute: "alt" },
                    span: { selector: "header.entry-header span" },
                    pic: { selector: "img.video-main-thumb", attribute: "src" },
                    picOriginal: { selector: "img.video-main-thumb", attribute: "data-original" },
                    duration: { selector: "span.duration" },
                },
            },
        },
    });
    const headingRow = Array.isArray(result.heading) && result.heading.length ? result.heading[0] : null;
    const heading = clean(headingRow && headingRow.text);
    if (/nothing found/i.test(heading)) return [];
    const rows = Array.isArray(result.items) ? result.items : [];
    const output = [];
    const seen = new Set();
    for (const row of rows) {
        const id = toVodId(site, row.href);
        if (!id || seen.has(id)) continue;
        const title = clean(row.title) || clean(row.span) || clean(row.alt);
        if (!title) continue;
        const pic = resolveUrl(site, row.pic) || resolveUrl(site, row.picOriginal);
        seen.add(id);
        output.push({
            vod_id: id,
            vod_name: title,
            vod_pic: pic,
            vod_remarks: clean(row.duration),
        });
    }
    return output;
}
function maxPageFromHtml(html) {
    const source = String(html == null ? "" : html);
    const block = /<div class="pagination">([\s\S]*?)<\/div>/i.exec(source);
    if (!block) return 1;
    const inner = block[1];
    let max = 0;
    let match;
    const pagePattern = /\/page\/(\d+)(?:\/|["'?#])/gi;
    while ((match = pagePattern.exec(inner)) !== null) {
        const value = parseInt(match[1], 10);
        if (Number.isFinite(value) && value > max) max = value;
    }
    const currentPattern = /class="current"[^>]*>\s*(\d+)\s*</gi;
    while ((match = currentPattern.exec(inner)) !== null) {
        const value = parseInt(match[1], 10);
        if (Number.isFinite(value) && value > max) max = value;
    }
    return max > 0 ? max : 1;
}
function formatDuration(value) {
    const raw = clean(value);
    if (!raw) return "";
    const match = /^P(?:\d+D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?$/i.exec(raw);
    if (!match) return raw;
    const hours = parseInt(match[1] || "0", 10);
    const minutes = parseInt(match[2] || "0", 10);
    const seconds = Math.floor(parseFloat(match[3] || "0"));
    const mm = String(minutes).padStart(2, "0");
    const ss = String(seconds).padStart(2, "0");
    return hours > 0 ? hours + ":" + mm + ":" + ss : mm + ":" + ss;
}
function extractEmbedUrl(site, html) {
    const result = htmlQuery(html, {
        queries: {
            iframe: {
                selector: ".responsive-player iframe",
                maxRows: 1,
                fields: { src: { attribute: "src" } },
            },
            meta: {
                selector: 'meta[itemprop="embedURL"]',
                maxRows: 1,
                fields: { content: { attribute: "content" } },
            },
        },
    });
    const iframeRow = Array.isArray(result.iframe) && result.iframe.length ? result.iframe[0] : null;
    const metaRow = Array.isArray(result.meta) && result.meta.length ? result.meta[0] : null;
    return resolveUrl(site, (iframeRow && iframeRow.src) || (metaRow && metaRow.content));
}
function parseDetail(site, html, id) {
    const result = htmlQuery(html, {
        queries: {
            heading: {
                selector: "h1.entry-title",
                maxRows: 1,
                fields: { text: {} },
            },
            poster: {
                selector: 'meta[itemprop="thumbnailUrl"]',
                maxRows: 1,
                fields: { content: { attribute: "content" } },
            },
            duration: {
                selector: 'meta[itemprop="duration"]',
                maxRows: 1,
                fields: { content: { attribute: "content" } },
            },
            description: {
                selector: 'meta[itemprop="description"]',
                maxRows: 1,
                fields: { content: { attribute: "content" } },
            },
            descText: {
                selector: ".video-description .desc",
                maxRows: 1,
                fields: { text: {} },
            },
            date: {
                selector: "#video-date",
                maxRows: 1,
                fields: { text: {} },
            },
            actors: {
                selector: "#video-actors a",
                maxRows: 64,
                fields: { text: {} },
            },
            tags: {
                selector: ".tags-list a",
                maxRows: 32,
                fields: { text: {} },
            },
        },
    });
    const headingRow = Array.isArray(result.heading) && result.heading.length ? result.heading[0] : null;
    const title = clean(headingRow && headingRow.text);
    if (!title) return null;
    const posterRow = Array.isArray(result.poster) && result.poster.length ? result.poster[0] : null;
    const durationRow = Array.isArray(result.duration) && result.duration.length ? result.duration[0] : null;
    const descriptionRow = Array.isArray(result.description) && result.description.length ? result.description[0] : null;
    const descTextRow = Array.isArray(result.descText) && result.descText.length ? result.descText[0] : null;
    const dateRow = Array.isArray(result.date) && result.date.length ? result.date[0] : null;
    const actorRows = Array.isArray(result.actors) ? result.actors : [];
    const tagRows = Array.isArray(result.tags) ? result.tags : [];
    const poster = resolveUrl(site, posterRow && posterRow.content);
    const duration = formatDuration(durationRow && durationRow.content);
    const date = clean(dateRow && dateRow.text);
    const yearMatch = /(20\d{2})/.exec(date);
    const actors = actorRows.map((item) => clean(item.text)).filter((name) => name);
    const tags = tagRows.map((item) => clean(item.text)).filter((name) => name);
    const description = clean(descriptionRow && descriptionRow.content) || clean(descTextRow && descTextRow.text);
    return {
        vod_id: id,
        vod_name: title,
        vod_pic: poster,
        vod_year: yearMatch ? yearMatch[1] : "",
        vod_actor: actors.join(" / "),
        vod_content: description,
        vod_remarks: duration || date.replace(/^Date:\s*/i, ""),
        type_name: tags.join(" / "),
        vod_play_from: "线路1",
        vod_play_url: "正片$" + id,
    };
}
function normalizeMediaUrl(raw) {
    let url = decodeEntities(String(raw == null ? "" : raw).trim());
    if (!url) return "";
    if (url.startsWith("//")) url = "https:" + url;
    return /^https?:\/\//i.test(url) ? url : "";
}
function extractVideoUrl(html) {
    const source = String(html == null ? "" : html);
    const patterns = [
        /<source\b[^>]*\bsrc="([^"]+)"/i,
        /<source\b[^>]*\bsrc='([^']+)'/i,
        /<video\b[^>]*\bsrc="([^"]+)"/i,
        /<video\b[^>]*\bsrc='([^']+)'/i,
    ];
    for (const pattern of patterns) {
        const match = pattern.exec(source);
        if (!match) continue;
        const url = normalizeMediaUrl(match[1]);
        if (url) return url;
    }
    const text = source
        .replace(/\\u002[fF]/g, "/")
        .replace(/\\\//g, "/")
        .replace(/\\u0026/gi, "&");
    const match = /(?:https?:)?\/\/[^\s"'<>\\]+?\.(?:m3u8|mp4|flv|mpd|mkv)(?:\?[^\s"'<>\\]*)?/i.exec(text);
    return match ? normalizeMediaUrl(match[0]) : "";
}
export default class Kbjs extends Spider {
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
        this.pageSize = parsePositiveInt(this.options.pageSize, PAGE_SIZE);
        this.headers = Object.assign({}, HEADERS);
        this.headers["Referer"] = this.site + "/";
        if (this.options.ua) this.headers["User-Agent"] = String(this.options.ua);
    }
    async requestHtml(url) {
        let lastCode = 0;
        for (let attempt = 0; attempt < 2; attempt++) {
            const response = await this.net.req(url, {
                headers: this.headers,
                timeout: REQUEST_TIMEOUT,
                callTimeout: REQUEST_TIMEOUT + 10000,
            });
            if (response.error) throw new Error(String(response.error));
            const code = response.code;
            lastCode = code;
            if (RETRY_STATUS.indexOf(code) >= 0 && attempt === 0) {
                await this.net.sleep(1500);
                continue;
            }
            if (code < 200 || code >= 300) throw new Error("HTTP " + code);
            const content = String(response.content == null ? "" : response.content);
            if (!content) throw new Error("空响应");
            return content;
        }
        throw new Error("HTTP " + lastCode);
    }
    pageUrl(basePath, pageNo, sort, extraQuery) {
        let url = this.site + basePath;
        if (pageNo > 1) url += "page/" + pageNo + "/";
        const params = [];
        if (sort) params.push("filter=" + encodeURIComponent(sort));
        if (extraQuery) params.push(extraQuery);
        return params.length ? url + "?" + params.join("&") : url;
    }
    async homeContent(filter) {
        const classes = [{ type_id: "home", type_name: "首页" }];
        for (const category of CATEGORIES) {
            classes.push({ type_id: category.id, type_name: category.name });
        }
        if (!filter) return { class: classes };
        const filters = {};
        const options = SORTS.map((item) => ({ n: item.n, v: item.v }));
        for (const item of classes) {
            filters[item.type_id] = [{ key: "filter", name: "排序", value: options }];
        }
        return { class: classes, filters: filters };
    }
    async homeVideoContent() {
        const html = await this.requestHtml(this.site + "/");
        return { list: parseListing(this.site, html) };
    }
    async categoryContent(tid, pg, filter, extend) {
        const typeId = String(tid == null ? "" : tid);
        const pageNo = Math.max(1, parseInt(pg, 10) || 1);
        let selected = {};
        if (extend && typeof extend === "object") selected = extend;
        else if (typeof extend === "string" && extend.trim()) {
            try {
                selected = JSON.parse(extend) || {};
            } catch (error) {
                selected = {};
            }
        }
        const sort = normalizeSort(selected.filter);
        let basePath = "";
        if (typeId === "home") {
            basePath = "/";
        } else {
            for (const category of CATEGORIES) {
                if (category.id === typeId) {
                    basePath = "/category/" + category.id + "/";
                    break;
                }
            }
        }
        if (!basePath) return page([], pageNo, this.pageSize);
        const url = this.pageUrl(basePath, pageNo, sort, "");
        const html = await this.requestHtml(url);
        return {
            list: parseListing(this.site, html),
            page: pageNo,
            pagecount: maxPageFromHtml(html),
            limit: this.pageSize,
        };
    }
    async searchContent(key, quick, pg = "1") {
        const keyword = clean(key);
        const pageNo = Math.max(1, parseInt(pg, 10) || 1);
        if (!keyword) return page([], pageNo, this.pageSize);
        const url = this.pageUrl("/", pageNo, "", "s=" + encodeURIComponent(keyword));
        const html = await this.requestHtml(url);
        return {
            list: parseListing(this.site, html),
            page: pageNo,
            pagecount: maxPageFromHtml(html),
            limit: this.pageSize,
        };
    }
    async detailContent(ids) {
        const list = [];
        const values = Array.isArray(ids) ? ids : [ids];
        let firstError = null;
        for (const value of values) {
            const raw = clean(value);
            if (!raw) continue;
            const id = toVodId(this.site, raw) || raw;
            const url = toAbsoluteUrl(this.site, id);
            if (!url) continue;
            try {
                const html = await this.requestHtml(url);
                const item = parseDetail(this.site, html, id);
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
        const target = clean(id);
        if (!target) return { parse: 0, jx: 0, msg: "无效播放地址" };
        let embedUrl = "";
        if (/player-x\.php/i.test(target)) {
            embedUrl = toAbsoluteUrl(this.site, target);
        } else {
            const detailUrl = toAbsoluteUrl(this.site, target);
            if (!detailUrl) return { parse: 0, jx: 0, msg: "无效播放地址" };
            const detailHtml = await this.requestHtml(detailUrl);
            embedUrl = extractEmbedUrl(this.site, detailHtml);
        }
        if (!embedUrl) return { parse: 0, jx: 0, msg: "未找到播放来源" };
        const playerHtml = await this.requestHtml(embedUrl);
        const videoUrl = extractVideoUrl(playerHtml);
        if (!videoUrl) return { parse: 0, jx: 0, msg: "未找到视频地址" };
        return {
            parse: 0,
            jx: 0,
            url: videoUrl,
            header: {
                "User-Agent": this.headers["User-Agent"],
                "Referer": this.site + "/",
            },
        };
    }
}
