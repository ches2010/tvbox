// FongMi / OK影视 / 影视仓 QuickJS Spider
// 目标站点：https://yingsk.wiki/ （tv.yingsk.wiki 会 301 跳转到主站）
// 仅实现公开页面解析；站内内容与版权归原站点所有。
import { Spider, htmlQuery, page } from "catvod";
const SITE = "https://yingsk.wiki";
const HOME_CATE = "237";
const PAGE_SIZE = 20;
const REQUEST_TIMEOUT = 20000;
// 家庭宽带优先用普通浏览器 UA；数据中心 IP 被空 466 拦截时，回退到可读取公开页面的爬虫 UA。
const UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
    "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)",
    "Mozilla/5.0 (compatible; Baiduspider/2.0; +http://www.baidu.com/search/spider.html)",
];
const BASE_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9",
};
const FALLBACK_GROUPS = [
    { id: "38", name: "网黄", subs: [] },
    { id: "68", name: "传媒", subs: [] },
    { id: "93", name: "福利姬", subs: [] },
    { id: "114", name: "黑料", subs: [] },
    { id: "127", name: "P站", subs: [] },
    { id: "147", name: "探花", subs: [] },
    { id: "163", name: "乱伦", subs: [] },
    { id: "174", name: "三级片", subs: [] },
    { id: "185", name: "直播", subs: [] },
    { id: "199", name: "制服", subs: [] },
    { id: "213", name: "日韩", subs: [] },
    { id: "236", name: "欧美", subs: [] },
    { id: "257", name: "综艺", subs: [] },
    { id: "278", name: "影院", subs: [] },
];
let GROUPS_CACHE = null;
let HOME_HTML = null;
function clean(value) {
    return String(value == null ? "" : value).replace(/\s+/g, " ").trim();
}
function unique(values) {
    const seen = new Set();
    const result = [];
    for (const value of values) {
        if (!value || seen.has(value)) continue;
        seen.add(value);
        result.push(value);
    }
    return result;
}
function absoluteUrl(value) {
    const url = String(value == null ? "" : value).trim();
    if (!url) return "";
    if (/^https?:\/\//i.test(url)) return url;
    if (url.startsWith("//")) return "https:" + url;
    return SITE + (url.startsWith("/") ? url : "/" + url);
}
function videoIdFromHref(value) {
    const match = /\/video\/(\d+)\/?/.exec(String(value == null ? "" : value));
    return match ? match[1] : "";
}
function compareNumericIdDesc(left, right) {
    const a = String(left == null ? "" : left);
    const b = String(right == null ? "" : right);
    if (a.length !== b.length) return b.length - a.length;
    if (a === b) return 0;
    return a < b ? 1 : -1;
}
function parseGroups(html) {
    const parsed = htmlQuery(html, {
        queries: {
            groups: {
                selector: "#pcNav div.tp5-nav-item",
                maxRows: 1000,
                fields: {
                    link: { attribute: "data-link" },
                    name: { selector: ".tp5-nav-btn" },
                    subHrefs: { selector: "a.tp5-dropdown-item", attribute: "href", all: true },
                    subNames: { selector: "a.tp5-dropdown-item", all: true },
                },
            },
        },
    });
    const sourceGroups = Array.isArray(parsed.groups) ? parsed.groups : [];
    const groups = [];
    for (const group of sourceGroups) {
        const groupMatch = /\/group-category\/cate(\d+)\//.exec(String(group.link || ""));
        if (!groupMatch) continue;
        const subHrefs = Array.isArray(group.subHrefs) ? group.subHrefs : [];
        const subNames = Array.isArray(group.subNames) ? group.subNames : [];
        const subs = [];
        for (let index = 0; index < subHrefs.length; index++) {
            const categoryMatch = /\/category\/cate(\d+)\//.exec(String(subHrefs[index] || ""));
            const name = clean(subNames[index]);
            if (categoryMatch && name) {
                subs.push({ id: categoryMatch[1], name });
            }
        }
        groups.push({ id: groupMatch[1], name: clean(group.name), subs });
    }
    return groups;
}
function parseItems(html) {
    const result = htmlQuery(html, {
        queries: {
            items: {
                selector: 'a[href^="/video/"]',
                maxRows: 1024,
                fields: {
                    href: { attribute: "href" },
                    aria: { attribute: "aria-label" },
                    title: { selector: "h3" },
                    pic: { selector: "img", attribute: "data-src" },
                    duration: { selector: "span.tp5-duration" },
                    views: { selector: "span.tp5-eye" },
                    tags: { selector: "span.tp5-tag-item", all: true },
                },
            },
        },
    });
    const items = Array.isArray(result.items) ? result.items : [];
    const output = [];
    const seen = new Set();
    for (const item of items) {
        const id = videoIdFromHref(item.href);
        if (!id || seen.has(id)) continue;
        let title = clean(item.title);
        if (!title) {
            title = clean(item.aria).replace(/-\d+$/, "").trim();
        }
        if (!title) continue;
        seen.add(id);
        const tags = unique((Array.isArray(item.tags) ? item.tags : []).map(clean));
        const card = {
            vod_id: id,
            vod_name: title,
            vod_pic: absoluteUrl(item.pic),
            vod_remarks: clean(item.duration) || clean(item.views),
        };
        if (tags.length) card.type_name = tags.join(" · ");
        output.push(card);
    }
    return output;
}
function maxPageFromHtml(html) {
    const nav = /<nav[^>]*id=["']pagination-nav["'][\s\S]*?<\/nav>/i.exec(html);
    if (!nav) return 1;
    let max = 1;
    const expression = /href="[^"]*?\/(\d+)\/"/g;
    let match;
    while ((match = expression.exec(nav[0])) !== null) {
        const value = parseInt(match[1], 10);
        if (Number.isFinite(value) && value > max) max = value;
    }
    return max;
}
function parseDetail(html, id) {
    const result = htmlQuery(html, {
        queries: {
            meta: {
                selector: 'meta[property="og:image"]',
                maxRows: 1,
                fields: { pic: { attribute: "content" } },
            },
            heading: {
                selector: "h1.only-pc",
                maxRows: 1,
                fields: { text: {} },
            },
            mobileTitle: {
                selector: "h2.tp5-detail-title",
                maxRows: 1,
                fields: { text: {} },
            },
            tags: {
                selector: "span.tp5-tags a",
                maxRows: 20,
                fields: { text: {} },
            },
            series: {
                selector: ".tp5-vd-infos a",
                maxRows: 10,
                fields: { text: {} },
            },
            views: {
                selector: ".tp5-eye2",
                maxRows: 1,
                fields: { text: {} },
            },
        },
    });
    const heading = Array.isArray(result.heading) && result.heading.length ? result.heading[0] : null;
    const mobile = Array.isArray(result.mobileTitle) && result.mobileTitle.length ? result.mobileTitle[0] : null;
    const title = clean(heading && heading.text) || clean(mobile && mobile.text);
    if (!title) return null;
    const meta = Array.isArray(result.meta) && result.meta.length ? result.meta[0] : null;
    const pic = absoluteUrl(meta && meta.pic);
    const tags = unique((Array.isArray(result.tags) ? result.tags : []).map((item) => clean(item.text)));
    const series = unique((Array.isArray(result.series) ? result.series : []).map((item) => clean(item.text)));
    const views = Array.isArray(result.views) && result.views.length ? clean(result.views[0].text) : "";
    const archive = /window\.__ARCHIVE_PLAYER__\s*=\s*(\{[\s\S]*?\});/.exec(html);
    if (!archive) return null;
    let player;
    try {
        player = JSON.parse(archive[1]);
    } catch (error) {
        return null;
    }
    const rawPath = clean(player.rawPath);
    if (!rawPath) return null;
    const cdnLine = clean(player.cdnLine);
    let url;
    if (/^https?:\/\//i.test(rawPath)) {
        url = rawPath;
    } else if (cdnLine) {
        url = cdnLine.replace(/\/+$/, "") + (rawPath.startsWith("/") ? rawPath : "/" + rawPath);
    } else {
        url = absoluteUrl(rawPath);
    }
    const yearMatch = /(?:image|video)\/(20\d{2})-\d{2}-\d{2}\//.exec(rawPath + " " + pic);
    const year = yearMatch ? yearMatch[1] : "";
    const contentParts = [];
    if (tags.length) contentParts.push("标签：" + tags.join("、"));
    if (series.length) contentParts.push("系列：" + series.join("、"));
    return {
        vod_id: id,
        vod_name: title,
        vod_pic: pic,
        vod_year: year,
        vod_actor: series.join("、"),
        vod_content: contentParts.join("；"),
        vod_remarks: views ? views + " 播放" : "",
        type_name: tags[0] || series[0] || "",
        vod_play_from: "影时空",
        vod_play_url: "正片$" + url,
    };
}
export default class Yingsk extends Spider {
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
        this.headers = Object.assign({}, BASE_HEADERS);
        this.uaPool = this.options.ua ? [String(this.options.ua)] : UA_POOL.slice();
        this.uaIndex = 0;
    }
    async requestHtml(url) {
        let lastCode = 0;
        for (let attempt = 0; attempt < this.uaPool.length; attempt++) {
            const userAgent = this.uaPool[this.uaIndex % this.uaPool.length];
            const headers = Object.assign({}, this.headers, { "User-Agent": userAgent });
            const response = await this.net.req(url, {
                headers,
                timeout: REQUEST_TIMEOUT,
                callTimeout: REQUEST_TIMEOUT + 10000,
            });
            if (response.error) throw new Error(String(response.error));
            const code = response.code;
            if (code === 429 || code === 463 || code === 466) {
                lastCode = code;
                this.uaIndex = (this.uaIndex + 1) % this.uaPool.length;
                if (attempt < this.uaPool.length - 1) {
                    if (this.net.sleep) await this.net.sleep(600);
                    continue;
                }
            }
            if (code < 200 || code >= 300) throw new Error("HTTP " + code);
            const content = String(response.content == null ? "" : response.content);
            if (!content) throw new Error("空响应");
            return content;
        }
        throw new Error("HTTP " + lastCode);
    }
    async loadGroups() {
        if (GROUPS_CACHE) return GROUPS_CACHE;
        let groups = [];
        try {
            const html = await this.requestHtml(SITE + "/");
            HOME_HTML = html;
            groups = parseGroups(html);
        } catch (error) {
            groups = [];
        }
        let subCount = 0;
        for (const group of groups) subCount += (group.subs || []).length;
        if (!groups.length || subCount === 0) {
            // 首页被精简或临时限流时，用分类页导航补齐分组与子类。
            try {
                const html = await this.requestHtml(SITE + "/category/cate" + HOME_CATE + "/1/");
                const fallbackGroups = parseGroups(html);
                if (fallbackGroups.length) groups = fallbackGroups;
            } catch (error) {
                // 保留现有分组。
            }
        }
        if (!groups.length) throw new Error("未解析到分类");
        GROUPS_CACHE = groups;
        return groups;
    }
    async homeContent(filter) {
        let groups;
        try {
            groups = await this.loadGroups();
        } catch (error) {
            groups = FALLBACK_GROUPS;
        }
        const classes = [{ type_id: "rec", type_name: "推荐" }];
        const filters = {};
        for (const group of groups) {
            classes.push({ type_id: "g" + group.id, type_name: group.name });
            const values = [{ n: "全部", v: "" }];
            for (const sub of group.subs || []) {
                values.push({ n: sub.name, v: "c" + sub.id });
            }
            filters["g" + group.id] = [{ key: "cat", name: "子类", value: values }];
        }
        return filter ? { class: classes, filters } : { class: classes };
    }
    async homeVideoContent() {
        try {
            const html = HOME_HTML || (await this.requestHtml(SITE + "/category/cate" + HOME_CATE + "/1/"));
            const items = parseItems(html);
            items.sort((left, right) => compareNumericIdDesc(left.vod_id, right.vod_id));
            return { list: items.slice(0, PAGE_SIZE) };
        } catch (error) {
            return { list: [] };
        }
    }
    async categoryContent(tid, pg, filter, extend) {
        const pageNo = Math.max(1, parseInt(pg, 10) || 1);
        const selected = extend && typeof extend === "object" ? extend : {};
        const typeId = String(tid == null ? "" : tid);
        let categoryId = "";
        if (typeId === "rec") {
            categoryId = HOME_CATE;
        } else if (typeId.startsWith("c")) {
            categoryId = typeId.slice(1);
        } else if (typeId.startsWith("g")) {
            const sub = String(selected.cat == null ? "" : selected.cat);
            if (sub.startsWith("c")) {
                categoryId = sub.slice(1);
            } else {
                return await this.groupContent(typeId.slice(1), pageNo);
            }
        }
        if (!categoryId) {
            return { list: [], page: pageNo, pagecount: 1, limit: PAGE_SIZE };
        }
        const html = await this.requestHtml(SITE + "/category/cate" + categoryId + "/" + pageNo + "/");
        return {
            list: parseItems(html),
            page: pageNo,
            pagecount: maxPageFromHtml(html),
            limit: PAGE_SIZE,
        };
    }
    async groupContent(groupId, pageNo) {
        const cacheKey = "yingsk:group:" + groupId;
        const url = SITE + "/group-category/cate" + groupId + "/";
        let html;
        if (this.net.cached) {
            html = await this.net.cached(cacheKey, { ttl: 300000 }, async () => {
                return await this.requestHtml(url);
            });
        } else {
            html = await this.requestHtml(url);
        }
        const items = parseItems(html);
        items.sort((left, right) => compareNumericIdDesc(left.vod_id, right.vod_id));
        return page(items, pageNo, PAGE_SIZE);
    }
    async searchContent(key, quick, pg) {
        const keyword = clean(key);
        if (!keyword) {
            return { list: [], page: 1, pagecount: 1, limit: PAGE_SIZE };
        }
        const pageNo = Math.max(1, parseInt(pg, 10) || 1);
        const html = await this.requestHtml(
            SITE + "/search/" + encodeURIComponent(keyword) + "/" + pageNo + "/"
        );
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
                const html = await this.requestHtml(SITE + "/video/" + id + "/");
                const item = parseDetail(html, id);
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
