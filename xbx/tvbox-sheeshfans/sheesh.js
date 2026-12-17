// FongMi / OK影视 / 影视仓 QuickJS Spider
// 目标站点：https://sheeshfans.com/
// 仅实现公开页面解析；站内内容与版权归原站点所有。
import { Spider, htmlQuery } from "catvod";
const SITE = "https://sheeshfans.com";
const PAGE_SIZE = 20;
const REQUEST_TIMEOUT = 20000;
const HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
};
const CATEGORIES = [
    { slug: "only-fans", name: "Only fans" },
    { slug: "big-tits", name: "Big Tits" },
    { slug: "big-ass", name: "Big Ass" },
    { slug: "sex", name: "Sex" },
    { slug: "dildos-and-toys", name: "Dildos & Toys" },
    { slug: "masturbation", name: "Masturbation" },
    { slug: "big-boobs", name: "Big Boobs" },
    { slug: "pov", name: "POV" },
    { slug: "striptease", name: "Striptease" },
    { slug: "ass", name: "Ass" },
    { slug: "solo", name: "Solo" },
    { slug: "tattoo", name: "Tattoo" },
    { slug: "missionary", name: "Missionary" },
    { slug: "milf-and-mature", name: "MILF & Mature" },
];
function clean(value) {
    return String(value == null ? "" : value).replace(/\s+/g, " ").trim();
}
function absoluteUrl(value) {
    const url = clean(value);
    if (!url) return "";
    if (/^https?:\/\//i.test(url)) return url;
    if (url.startsWith("//")) return "https:" + url;
    return SITE + (url.startsWith("/") ? url : "/" + url);
}
function videoIdFromHref(value) {
    const match = /\/video\/(\d+)\//.exec(String(value == null ? "" : value));
    return match ? match[1] : "";
}
function parseItems(html) {
    const result = htmlQuery(html, {
        queries: {
            main: {
                selector: "a[data-rt]",
                maxRows: 1024,
                fields: {
                    href: { attribute: "href" },
                    title: { attribute: "title" },
                    pic: { selector: "img", attribute: "src" },
                    picLazy: { selector: "img", attribute: "data-original" },
                    duration: { selector: ".time" },
                    quality: { selector: ".quality" },
                },
            },
            search: {
                selector: "div.thumb-landscape.item",
                maxRows: 1024,
                fields: {
                    href: { selector: 'a[href*="/video/"]', attribute: "href" },
                    title: { selector: 'a[href*="/video/"]', attribute: "title" },
                    pic: { selector: "img", attribute: "src" },
                    picLazy: { selector: "img", attribute: "data-original" },
                    duration: { selector: ".time" },
                    quality: { selector: ".quality" },
                },
            },
        },
    });
    const rows = [];
    if (Array.isArray(result.main)) rows.push(...result.main);
    if (Array.isArray(result.search)) rows.push(...result.search);
    const output = [];
    const seen = new Set();
    for (const row of rows) {
        const id = videoIdFromHref(row.href);
        if (!id || seen.has(id)) continue;
        const title = clean(row.title);
        if (!title) continue;
        let pic = clean(row.pic);
        if (!pic || pic.indexOf("data:image") >= 0) pic = clean(row.picLazy);
        const quality = clean(row.quality);
        const duration = clean(row.duration);
        const remarks = [quality, duration].filter(Boolean).join(" · ");
        seen.add(id);
        output.push({
            vod_id: id,
            vod_name: title,
            vod_pic: absoluteUrl(pic),
            vod_remarks: remarks,
        });
    }
    return output;
}
function maxPageFromHtml(html) {
    let max = 1;
    const data = /data-parameters="[^"]*from_videos\+from_albums:(\d+)"/g;
    let match;
    while ((match = data.exec(html)) !== null) {
        const value = parseInt(match[1], 10);
        if (Number.isFinite(value) && value > max) max = value;
    }
    if (max > 1) return max;
    const pageLink = /href="[^"]*\/(\d+)\/"[^>]*>\s*<span>\s*\d+\s*<\/span>/g;
    while ((match = pageLink.exec(html)) !== null) {
        const value = parseInt(match[1], 10);
        if (Number.isFinite(value) && value > max) max = value;
    }
    return max;
}
function extractMediaUrl(html) {
    let match = /video_url:\s*['"]([^'"]+)['"]/.exec(html);
    let url = match ? match[1] : "";
    if (!url) {
        match = /"contentUrl":\s*"([^"]+)"/.exec(html);
        if (match) url = match[1].replace(/\\\//g, "/");
    }
    url = clean(url);
    if (!url) return "";
    if (!/^https?:\/\//i.test(url)) return absoluteUrl(url);
    return url;
}
function parseDetail(html, id) {
    const result = htmlQuery(html, {
        queries: {
            heading: {
                selector: "h1.title",
                maxRows: 1,
                fields: { text: {} },
            },
            meta: {
                selector: ".date-list li span",
                maxRows: 10,
                fields: { text: {} },
            },
            categorySpans: {
                selector: ".categories-list a span",
                maxRows: 60,
                fields: { text: {} },
            },
            tags: {
                selector: ".aside-tags a",
                maxRows: 30,
                fields: { text: {} },
            },
            description: {
                selector: ".player-description",
                maxRows: 1,
                fields: { text: {} },
            },
            poster: {
                selector: 'meta[property="og:image"]',
                maxRows: 1,
                fields: { content: { attribute: "content" } },
            },
        },
    });
    const heading = Array.isArray(result.heading) && result.heading.length ? result.heading[0] : null;
    const title = clean(heading && heading.text);
    if (!title) return null;
    const metaRows = Array.isArray(result.meta) ? result.meta : [];
    const meta = metaRows.map((item) => clean(item.text));
    const views = meta[0] || "";
    const duration = meta[1] || "";
    const relativeDate = meta[2] || "";
    const upload = /"uploadDate":\s*"(20\d{2})/.exec(html);
    const year = upload ? upload[1] : "";
    const categories = [];
    for (const item of result.categorySpans || []) {
        const value = clean(item.text);
        if (!value) continue;
        // 每个分类由“名称 + 数量”两个 span 组成，跳过纯数量 span。
        if (/^\d+(?:\.\d+)?[KM]?$/.test(value)) continue;
        if (categories.indexOf(value) < 0) categories.push(value);
    }
    const tags = [];
    for (const item of result.tags || []) {
        const value = clean(item.text);
        if (value && tags.indexOf(value) < 0) tags.push(value);
    }
    const descriptionRow = Array.isArray(result.description) && result.description.length ? result.description[0] : null;
    const description = clean(descriptionRow && descriptionRow.text);
    const posterRow = Array.isArray(result.poster) && result.poster.length ? result.poster[0] : null;
    const poster = absoluteUrl(posterRow && posterRow.content);
    const contentParts = [];
    if (description) contentParts.push(description);
    if (categories.length) contentParts.push("分类：" + categories.join("、"));
    if (tags.length) contentParts.push("标签：" + tags.join("、"));
    if (views) contentParts.push("观看：" + views);
    return {
        vod_id: id,
        vod_name: title,
        vod_pic: poster,
        vod_year: year,
        vod_area: "",
        vod_actor: "",
        vod_content: contentParts.join("；"),
        vod_remarks: duration || relativeDate,
        type_name: categories[0] || "",
        vod_play_from: "SheeshFans",
        vod_play_url: "正片$" + id,
    };
}
export default class Sheeshfans extends Spider {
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
        this.headers = Object.assign({}, HEADERS);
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
            if ((code === 429 || code === 500 || code === 502 || code === 503) && attempt === 0) {
                if (this.net.sleep) await this.net.sleep(1500);
                continue;
            }
            if (code < 200 || code >= 300) throw new Error("HTTP " + code);
            const content = String(response.content == null ? "" : response.content);
            if (!content) throw new Error("空响应");
            return content;
        }
        throw new Error("HTTP " + lastCode);
    }
    async homeContent(filter) {
        const classes = [
            { type_id: "rec", type_name: "推荐" },
            { type_id: "latest", type_name: "最新" },
        ];
        for (const category of CATEGORIES) {
            classes.push({ type_id: category.slug, type_name: category.name });
        }
        return filter ? { class: classes, filters: {} } : { class: classes };
    }
    async homeVideoContent() {
        try {
            const html = await this.requestHtml(SITE + "/");
            const items = parseItems(html);
            return { list: items.slice(0, 20) };
        } catch (error) {
            return { list: [] };
        }
    }
    async categoryContent(tid, pg, filter, extend) {
        const typeId = String(tid == null ? "" : tid);
        const pageNo = Math.max(1, parseInt(pg, 10) || 1);
        if (typeId === "rec") {
            try {
                const html = await this.requestHtml(SITE + "/");
                return {
                    list: parseItems(html).slice(0, PAGE_SIZE),
                    page: 1,
                    pagecount: 1,
                    limit: PAGE_SIZE,
                };
            } catch (error) {
                return { list: [], page: 1, pagecount: 1, limit: PAGE_SIZE };
            }
        }
        let url;
        if (typeId === "latest") {
            url = pageNo === 1 ? SITE + "/latest-updates/" : SITE + "/latest-updates/" + pageNo + "/";
        } else {
            url = pageNo === 1
                ? SITE + "/categories/" + typeId + "/"
                : SITE + "/categories/" + typeId + "/" + pageNo + "/";
        }
        const html = await this.requestHtml(url);
        return {
            list: parseItems(html),
            page: pageNo,
            pagecount: maxPageFromHtml(html),
            limit: PAGE_SIZE,
        };
    }
    async searchContent(key, quick, pg) {
        const keyword = clean(key);
        if (!keyword) {
            return { list: [], page: 1, pagecount: 1, limit: PAGE_SIZE };
        }
        const pageNo = Math.max(1, parseInt(pg, 10) || 1);
        const url = SITE + "/search/?q=" + encodeURIComponent(keyword) + "&from_videos=" + pageNo;
        const html = await this.requestHtml(url);
        return {
            list: parseItems(html),
            page: pageNo,
            pagecount: maxPageFromHtml(html),
            limit: PAGE_SIZE,
        };
    }
    async detailContent(ids) {
        const list = [];
        const values = Array.isArray(ids) ? ids : [ids];
        for (const value of values) {
            const raw = String(value == null ? "" : value).trim();
            let id = videoIdFromHref(raw);
            if (!id) {
                const direct = /^(\d+)$/.exec(raw);
                if (direct) id = direct[1];
            }
            if (!id) continue;
            try {
                const html = await this.requestHtml(SITE + "/video/" + id + "/x/");
                const item = parseDetail(html, id);
                if (item) list.push(item);
            } catch (error) {
                // 单个详情失败不应阻断同批其他条目。
            }
        }
        if (!list.length) return { list: [], msg: "详情获取失败" };
        return { list };
    }
    async playerContent(flag, id, vipFlags) {
        const value = clean(id);
        try {
            if (/^https?:\/\//i.test(value) && /\.(?:mp4|m3u8)(?:\?|$)/i.test(value)) {
                return { parse: 0, jx: 0, url: value };
            }
            let pageUrl = "";
            if (/^\d+$/.test(value)) {
                pageUrl = SITE + "/video/" + value + "/x/";
            } else if (/^https?:\/\//i.test(value)) {
                pageUrl = value;
            } else if (/\/video\/\d+\//.test(value)) {
                pageUrl = absoluteUrl(value);
            }
            if (!pageUrl) return { parse: 0, jx: 0, msg: "无效播放地址" };
            const html = await this.requestHtml(pageUrl);
            const mediaUrl = extractMediaUrl(html);
            if (!mediaUrl) return { parse: 0, jx: 0, msg: "未找到视频地址" };
            return { parse: 0, jx: 0, url: mediaUrl };
        } catch (error) {
            return { parse: 0, jx: 0, msg: String(error && error.message ? error.message : error) };
        }
    }
}
