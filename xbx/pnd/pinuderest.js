// FongMi / OK影视 / 影视仓 QuickJS Spider
// 目标站点：https://pinuderest.com/
// 站点为 WordPress；视频集中在 Hot Onlyfans Videos 分类（ID 7159）。
// 仅实现公开页面解析；站内内容与版权归原站点所有。

import { Spider } from "catvod";

const SITE = "https://pinuderest.com";
const API = SITE + "/wp-json/wp/v2";
const VIDEO_CAT = "7159";
const PAGE_SIZE = 20;
const REQUEST_TIMEOUT = 20000;
const LIST_FIELDS = "id,date,link,title,yoast_head_json";

const HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json,text/plain,*/*",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
};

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

function decodeEntities(value) {
    let text = String(value == null ? "" : value);
    text = text.replace(/&#(\d+);/g, function (all, number) {
        const code = parseInt(number, 10);
        return code > 0 ? String.fromCharCode(code) : all;
    });
    text = text.replace(/&#x([0-9a-f]+);/gi, function (all, number) {
        const code = parseInt(number, 16);
        return code > 0 ? String.fromCharCode(code) : all;
    });
    return text
        .replace(/&amp;/g, "&")
        .replace(/&quot;/g, '"')
        .replace(/&#039;/g, "'")
        .replace(/&apos;/g, "'")
        .replace(/&lt;/g, "<")
        .replace(/&gt;/g, ">")
        .replace(/&nbsp;/g, " ");
}

function stripHtml(value) {
    return clean(decodeEntities(String(value == null ? "" : value).replace(/<[^>]+>/g, " ")));
}

function posterFromPost(post) {
    const seo = post && post.yoast_head_json;
    const images = seo && seo.og_image;
    if (Array.isArray(images) && images.length && images[0]) {
        return absoluteUrl(images[0].url || "");
    }
    return "";
}

function dateFromPost(post) {
    return clean(post && post.date).slice(0, 10);
}

function parseList(json) {
    const data = typeof json === "string" ? JSON.parse(json) : json;
    if (!Array.isArray(data)) return [];

    const output = [];
    const seen = new Set();
    for (const post of data) {
        const id = String(post && post.id != null ? post.id : "").trim();
        if (!/^\d+$/.test(id) || seen.has(id)) continue;

        const title = clean(decodeEntities(post.title && post.title.rendered));
        if (!title) continue;

        seen.add(id);
        output.push({
            vod_id: id,
            vod_name: title,
            vod_pic: posterFromPost(post),
            vod_remarks: dateFromPost(post),
        });
    }
    return output;
}

function extractVideoUrl(html) {
    const text = String(html == null ? "" : html);
    let match = /<video[^>]*\bsrc\s*=\s*["']([^"']+)["']/i.exec(text);
    if (match) return absoluteUrl(match[1]);

    match = /<source[^>]*\bsrc\s*=\s*["']([^"']+)["']/i.exec(text);
    if (match) return absoluteUrl(match[1]);

    match = /https?:\/\/[^\s"'<>]+\.(?:mp4|m3u8)(?:\?[^\s"'<>]*)?/i.exec(text);
    return match ? absoluteUrl(match[0]) : "";
}

function parseDetail(post) {
    if (!post || post.id == null) return null;

    const title = clean(decodeEntities(post.title && post.title.rendered));
    if (!title) return null;

    const contentHtml = post.content && post.content.rendered ? post.content.rendered : "";
    const mediaUrl = extractVideoUrl(contentHtml);
    if (!mediaUrl) return null;

    const date = dateFromPost(post);
    const excerpt = stripHtml(post.excerpt && post.excerpt.rendered);
    const seoDesc = post.yoast_head_json && post.yoast_head_json.og_description
        ? stripHtml(post.yoast_head_json.og_description)
        : "";
    const description = excerpt || seoDesc;

    const parts = [];
    if (description) parts.push(description);
    if (date) parts.push("日期：" + date);

    return {
        vod_id: String(post.id),
        vod_name: title,
        vod_pic: posterFromPost(post),
        vod_year: date ? date.slice(0, 4) : "",
        vod_area: "",
        vod_actor: "",
        vod_content: parts.join("；"),
        vod_remarks: date,
        type_name: "Hot Onlyfans Videos",
        vod_play_from: "Pinuderest",
        vod_play_url: "正片$" + mediaUrl,
    };
}

function headerValue(headers, name) {
    if (!headers) return "";
    const wanted = String(name).toLowerCase();

    if (typeof headers.get === "function") {
        const value = headers.get(name);
        if (value != null) return String(value);
    }

    if (Array.isArray(headers)) {
        for (const item of headers) {
            if (item && String(item.name || "").toLowerCase() === wanted) {
                return clean(Array.isArray(item.value) ? item.value.join(", ") : item.value);
            }
        }
    }

    for (const key in headers) {
        if (String(key).toLowerCase() === wanted) {
            const value = headers[key];
            return clean(Array.isArray(value) ? value.join(", ") : value);
        }
    }
    return "";
}

function pageCountFromHeaders(headers) {
    const pages = parseInt(headerValue(headers, "x-wp-totalpages"), 10);
    if (Number.isFinite(pages) && pages > 0) return pages;

    const total = parseInt(headerValue(headers, "x-wp-total"), 10);
    if (Number.isFinite(total) && total > 0) {
        return Math.max(1, Math.ceil(total / PAGE_SIZE));
    }
    return 1;
}

export default class Pinuderest extends Spider {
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

    async requestJson(url) {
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
            if (code === 400) {
                // WordPress 在页码越界时返回 400；按空页处理。
                return { data: [], headers: response.headers || {} };
            }
            if ((code === 429 || code === 500 || code === 502 || code === 503) && attempt === 0) {
                if (this.net.sleep) await this.net.sleep(1500);
                continue;
            }
            if (code < 200 || code >= 300) throw new Error("HTTP " + code);

            const content = String(response.content == null ? "" : response.content);
            if (!content) throw new Error("空响应");

            let data;
            try {
                data = JSON.parse(content);
            } catch (error) {
                throw new Error("JSON 解析失败");
            }
            return { data: data, headers: response.headers || {} };
        }
        throw new Error("HTTP " + lastCode);
    }

    async fetchList(pageNo, keyword) {
        const page = Math.max(1, parseInt(pageNo, 10) || 1);
        let url = API + "/posts?per_page=" + PAGE_SIZE
            + "&page=" + page
            + "&categories=" + VIDEO_CAT
            + "&_fields=" + LIST_FIELDS;

        if (keyword) {
            url += "&search=" + encodeURIComponent(keyword);
        }

        const result = await this.requestJson(url);
        return {
            list: parseList(result.data),
            page: page,
            pagecount: pageCountFromHeaders(result.headers),
            limit: PAGE_SIZE,
        };
    }

    async homeContent(filter) {
        const classes = [
            { type_id: "rec", type_name: "推荐" },
            { type_id: "latest", type_name: "最新" },
        ];
        return filter ? { class: classes, filters: {} } : { class: classes };
    }

    async homeVideoContent() {
        try {
            const result = await this.fetchList(1, "");
            return { list: result.list };
        } catch (error) {
            return { list: [] };
        }
    }

    async categoryContent(tid, pg, filter, extend) {
        const typeId = String(tid == null ? "" : tid);
        const pageNo = Math.max(1, parseInt(pg, 10) || 1);

        if (typeId === "rec") {
            try {
                const result = await this.fetchList(1, "");
                return {
                    list: result.list,
                    page: 1,
                    pagecount: 1,
                    limit: PAGE_SIZE,
                };
            } catch (error) {
                return { list: [], page: 1, pagecount: 1, limit: PAGE_SIZE };
            }
        }

        return this.fetchList(pageNo, "");
    }

    async searchContent(key, quick, pg) {
        const keyword = clean(key);
        if (!keyword) {
            return { list: [], page: 1, pagecount: 1, limit: PAGE_SIZE };
        }
        return this.fetchList(pg, keyword);
    }

    async detailContent(ids) {
        const list = [];
        const values = Array.isArray(ids) ? ids : [ids];
        for (const value of values) {
            const raw = String(value == null ? "" : value).trim();
            const match = /^(\d+)$/.exec(raw);
            if (!match) continue;

            try {
                const result = await this.requestJson(API + "/posts/" + match[1]);
                const item = parseDetail(result.data);
                if (item) list.push(item);
            } catch (error) {
                // 单个详情失败不应阻断同批其他条目。
            }
        }
        if (!list.length) return { list: [], msg: "详情获取失败" };
        return { list };
    }

    playerContent(flag, id, vipFlags) {
        const url = clean(id);
        if (/^https?:\/\//i.test(url)) {
            return { parse: 0, jx: 0, url };
        }
        return { parse: 0, jx: 0, msg: "无效播放地址" };
    }
}
