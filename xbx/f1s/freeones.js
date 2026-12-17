// FongMi / OK影视 / 影视仓 QuickJS Spider
// 目标站点：https://www.freeones.com/movies/（FreeOnes Movies，TypeSense 搜索索引 + AdultEmpire 预告片）
// 仅实现公开数据解析；站内内容与版权归原站点所有，正片需在 freeones.com 购买。
import { Spider, page } from "catvod";
const SITE = "https://www.freeones.com";
const PAGE_SIZE = 30;
const REQUEST_TIMEOUT = 20000;
const DEFAULT_FILTER = "status:=active && genre:=straight";
const COLLECTION = "freeones-com_movies_alias";
const SERVERS = [
    { host: "search-fo-001.fsmgo.com", key: "VG5X3JiEEF2yiE1DKGohKKiMQgqExSlT" },
    { host: "search-fo-002.fsmgo.com", key: "KPRS7XExy9F1D4ELKEuvtF7d1arCoUYw" },
];
const LIST_FIELDS = "slug,title,length,front_cover_thumb,front_cover,quality,release_date,production_year";
const DETAIL_FIELDS = "id,slug,title,synopsis,front_cover,front_cover_thumb,back_cover,trailer,length,release_date,production_year,quality,studio,performers,categories,tags,genre,price_stream_48_hours,price_stream_lifetime,price_download,rating_average,views,scene_count,director,series,spoken_language";
const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";
const SORTS = [
    { n: "最新", v: "release_date_timestamp:desc" },
    { n: "评分最高", v: "rating_average:desc" },
    { n: "最多观看", v: "views:desc" },
    { n: "时长最长", v: "length:desc" },
];
const QUALITIES = [
    { n: "全部", v: "" },
    { n: "4K", v: "4K" },
    { n: "HD", v: "HD" },
    { n: "SD", v: "SD" },
];
const CLASSES = [
    { id: "movies", name: "全部影片" },
    { id: "categories", name: "分类" },
    { id: "studios", name: "片商" },
    { id: "years", name: "年份" },
    { id: "quality", name: "画质" },
];
function clean(value) {
    return String(value == null ? "" : value).replace(/\s+/g, " ").trim();
}
function positiveInt(value, fallback) {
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
        .replace(/&#0*34;/gi, '"')
        .replace(/&#0*39;/gi, "'")
        .replace(/&apos;/gi, "'")
        .replace(/&lt;/gi, "<")
        .replace(/&gt;/gi, ">");
}
function normalizeUrl(value) {
    let url = clean(value).replace(/&amp;/gi, "&");
    if (!url) return "";
    if (url.startsWith("//")) return "https:" + url;
    return /^https?:\/\//i.test(url) ? url : "";
}
function normalizeSlug(value) {
    let raw = clean(value);
    if (!raw) return "";
    try {
        raw = decodeURIComponent(raw);
    } catch (error) {
        raw = clean(raw);
    }
    const match = /\/movie\/([^/?#\s]+)/i.exec(raw);
    if (match) raw = match[1];
    raw = raw.replace(/^freeones:/i, "").replace(/^\/+|\/+$/g, "").toLowerCase();
    return /^[a-z0-9][a-z0-9_-]*$/.test(raw) ? raw : "";
}
function escapeFilterValue(value) {
    return String(value == null ? "" : value).replace(/\\/g, "\\\\").replace(/`/g, "\\`");
}
function encodeParams(params) {
    const parts = [];
    for (const key of Object.keys(params)) {
        if (params[key] == null) continue;
        parts.push(encodeURIComponent(key) + "=" + encodeURIComponent(String(params[key])));
    }
    return parts.join("&");
}
function formatLength(value) {
    const minutes = parseInt(value, 10);
    if (!Number.isFinite(minutes) || minutes <= 0) return "";
    const hours = Math.floor(minutes / 60);
    const mins = minutes % 60;
    return String(hours).padStart(2, "0") + ":" + String(mins).padStart(2, "0") + ":00";
}
function toStrings(value) {
    if (!Array.isArray(value)) return [];
    return value.map((item) => decodeEntities(clean(item))).filter((item) => item);
}
function normalizeSort(value) {
    const raw = clean(value);
    for (const item of SORTS) {
        if (item.v === raw) return raw;
    }
    return SORTS[0].v;
}
function mapListDoc(doc) {
    if (!doc) return null;
    const slug = normalizeSlug(doc.slug);
    if (!slug) return null;
    const title = decodeEntities(clean(doc.title)) || slug;
    const pic = normalizeUrl(doc.front_cover_thumb || doc.front_cover || doc.back_cover || "");
    const remarks = [formatLength(doc.length), clean(doc.quality)].filter((part) => part).join(" ");
    return { vod_id: slug, vod_name: title, vod_pic: pic, vod_remarks: remarks };
}
function buildContent(doc) {
    const lines = [];
    const synopsis = clean(doc.synopsis);
    if (synopsis) lines.push(synopsis, "");
    const meta = [];
    if (clean(doc.studio)) meta.push("片商: " + clean(doc.studio));
    if (clean(doc.director)) meta.push("导演: " + clean(doc.director));
    if (clean(doc.series)) meta.push("系列: " + clean(doc.series));
    const performers = toStrings(doc.performers);
    if (performers.length) meta.push("演员: " + performers.join(", "));
    const categories = toStrings(doc.categories);
    if (categories.length) meta.push("分类: " + categories.join(", "));
    const tags = toStrings(doc.tags);
    if (tags.length) meta.push("标签: " + tags.join(", "));
    const length = formatLength(doc.length);
    if (length) meta.push("时长: " + length);
    if (clean(doc.quality)) meta.push("画质: " + clean(doc.quality));
    if (clean(doc.release_date)) meta.push("发行: " + clean(doc.release_date));
    if (clean(doc.genre)) meta.push("类型: " + clean(doc.genre));
    const prices = [];
    if (doc.price_stream_48_hours != null && doc.price_stream_48_hours !== "") {
        prices.push("$" + doc.price_stream_48_hours + " / 48小时");
    }
    if (doc.price_stream_lifetime != null && doc.price_stream_lifetime !== "") {
        prices.push("$" + doc.price_stream_lifetime + " / 永久");
    }
    if (prices.length) meta.push("观看价格: " + prices.join("，") + "（正片需在 freeones.com 购买，本源仅提供预告片播放）");
    if (meta.length) lines.push(meta.join("\n"));
    return lines.join("\n").trim();
}
function mapDetailDoc(doc, slug) {
    const id = normalizeSlug(doc.slug) || slug;
    const title = decodeEntities(clean(doc.title)) || id;
    const categories = toStrings(doc.categories);
    const performers = toStrings(doc.performers);
    let year = "";
    if (doc.production_year != null && clean(doc.production_year)) year = clean(doc.production_year);
    else {
        const match = /(20\d{2})/.exec(clean(doc.release_date));
        year = match ? match[1] : "";
    }
    const trailer = normalizeUrl(doc.trailer);
    return {
        vod_id: id,
        vod_name: title,
        vod_pic: normalizeUrl(doc.front_cover || doc.front_cover_thumb || doc.back_cover || ""),
        vod_year: year,
        vod_actor: performers.join(" / "),
        vod_content: buildContent(doc),
        vod_remarks: [formatLength(doc.length), clean(doc.quality)].filter((part) => part).join(" ") || clean(doc.release_date),
        type_name: categories.slice(0, 4).join(" / ") || clean(doc.studio),
        vod_play_from: trailer ? "预告片" : "",
        vod_play_url: trailer ? "预告片$" + trailer : "",
    };
}
export default class Freeones extends Spider {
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
        this.servers = SERVERS;
        this.facets = null;
    }
    async tsRequest(params) {
        const query = encodeParams(params);
        let lastError = null;
        for (const server of this.servers) {
            const url = "https://" + server.host + "/collections/" + COLLECTION + "/documents/search?" + query;
            try {
                return await this.net.json(url, {
                    headers: {
                        "X-TYPESENSE-API-KEY": server.key,
                        "Accept": "application/json",
                    },
                    timeout: REQUEST_TIMEOUT,
                    callTimeout: REQUEST_TIMEOUT + 10000,
                });
            } catch (error) {
                lastError = error;
            }
        }
        throw lastError || new Error("TypeSense 请求失败");
    }
    async getFacets() {
        if (!this.facets) {
            const data = await this.tsRequest({
                q: "*",
                query_by: "title",
                filter_by: DEFAULT_FILTER,
                per_page: 1,
                page: 1,
                facet_by: "categories,studio,production_year,quality",
                max_facet_values: 50,
                include_fields: "slug",
            });
            if (!data || !Array.isArray(data.facet_counts)) throw new Error("TypeSense 分面数据格式错误");
            const counts = {};
            for (const group of data.facet_counts) {
                if (!group || !group.field_name) continue;
                counts[group.field_name] = (Array.isArray(group.counts) ? group.counts : [])
                    .filter((item) => item && item.value != null && String(item.value) !== "")
                    .map((item) => ({ n: decodeEntities(clean(item.value)), v: String(item.value) }));
            }
            this.facets = {
                categories: counts.categories || [],
                studios: counts.studio || [],
                years: counts.production_year || [],
            };
        }
        return this.facets;
    }
    buildPage(data, pageNo) {
        if (!data || !Array.isArray(data.hits)) throw new Error("TypeSense 返回格式错误");
        const list = [];
        const seen = new Set();
        for (const hit of data.hits) {
            const item = mapListDoc(hit && hit.document);
            if (!item || seen.has(item.vod_id)) continue;
            seen.add(item.vod_id);
            list.push(item);
        }
        const found = positiveInt(data.found, 0);
        const pagecount = found > 0 ? Math.ceil(found / PAGE_SIZE) : 1;
        return { list: list, page: pageNo, pagecount: pagecount, limit: PAGE_SIZE };
    }
    async homeContent(filter) {
        const classes = CLASSES.map((item) => ({ type_id: item.id, type_name: item.name }));
        if (!filter) return { class: classes };
        const facets = await this.getFacets();
        const sortOptions = SORTS.map((item) => ({ n: item.n, v: item.v }));
        const withAll = (options) => [{ n: "全部", v: "" }].concat(options);
        const filters = {
            movies: [{ key: "sort", name: "排序", value: sortOptions }],
            categories: [{ key: "category", name: "分类", value: withAll(facets.categories) }, { key: "sort", name: "排序", value: sortOptions }],
            studios: [{ key: "studio", name: "片商", value: withAll(facets.studios) }, { key: "sort", name: "排序", value: sortOptions }],
            years: [{ key: "year", name: "年份", value: withAll(facets.years) }, { key: "sort", name: "排序", value: sortOptions }],
            quality: [{ key: "quality", name: "画质", value: QUALITIES }, { key: "sort", name: "排序", value: sortOptions }],
        };
        return { class: classes, filters: filters };
    }
    async homeVideoContent() {
        const data = await this.tsRequest({
            q: "*",
            query_by: "title",
            filter_by: DEFAULT_FILTER,
            sort_by: SORTS[0].v,
            per_page: PAGE_SIZE,
            page: 1,
            include_fields: LIST_FIELDS,
        });
        return { list: this.buildPage(data, 1).list };
    }
    async categoryContent(tid, pg, filter, extend) {
        const typeId = String(tid == null ? "" : tid);
        const pageNo = Math.max(1, parseInt(pg, 10) || 1);
        let known = false;
        for (const item of CLASSES) {
            if (item.id === typeId) known = true;
        }
        if (!known) return page([], pageNo, PAGE_SIZE);
        let selected = {};
        if (extend && typeof extend === "object") selected = extend;
        else if (typeof extend === "string" && extend.trim()) {
            try {
                selected = JSON.parse(extend) || {};
            } catch (error) {
                selected = {};
            }
        }
        const conditions = [DEFAULT_FILTER];
        if (typeId === "categories") {
            const category = clean(selected.category);
            if (category) conditions.push("categories:=`" + escapeFilterValue(category) + "`");
        } else if (typeId === "studios") {
            const studio = clean(selected.studio);
            if (studio) conditions.push("studio:=`" + escapeFilterValue(studio) + "`");
        } else if (typeId === "years") {
            const year = clean(selected.year);
            if (/^\d{4}$/.test(year)) conditions.push("production_year:=" + year);
        } else if (typeId === "quality") {
            const quality = clean(selected.quality);
            let valid = false;
            for (const item of QUALITIES) {
                if (item.v && item.v === quality) valid = true;
            }
            if (valid) conditions.push("quality:=" + quality);
        }
        const data = await this.tsRequest({
            q: "*",
            query_by: "title",
            filter_by: conditions.join(" && "),
            sort_by: normalizeSort(selected.sort),
            per_page: PAGE_SIZE,
            page: pageNo,
            include_fields: LIST_FIELDS,
        });
        return this.buildPage(data, pageNo);
    }
    async searchContent(key, quick, pg = "1") {
        const keyword = clean(key);
        const pageNo = Math.max(1, parseInt(pg, 10) || 1);
        if (!keyword) return page([], pageNo, PAGE_SIZE);
        const data = await this.tsRequest({
            q: keyword,
            query_by: "title,performers,studio,categories,tags",
            filter_by: DEFAULT_FILTER,
            per_page: PAGE_SIZE,
            page: pageNo,
            include_fields: LIST_FIELDS,
        });
        return this.buildPage(data, pageNo);
    }
    async fetchDetail(slug) {
        const data = await this.tsRequest({
            q: "*",
            query_by: "title",
            filter_by: DEFAULT_FILTER + " && slug:=`" + escapeFilterValue(slug) + "`",
            per_page: 1,
            page: 1,
            include_fields: DETAIL_FIELDS,
        });
        if (!data || !Array.isArray(data.hits)) throw new Error("TypeSense 返回格式错误");
        if (!data.hits.length) throw new Error("未找到影片: " + slug);
        const doc = data.hits[0] && data.hits[0].document;
        if (!doc || !clean(doc.slug)) throw new Error("详情解析失败: " + slug);
        return mapDetailDoc(doc, slug);
    }
    async detailContent(ids) {
        const values = Array.isArray(ids) ? ids : [ids];
        const list = [];
        let firstError = null;
        for (const value of values) {
            const slug = normalizeSlug(value);
            if (!slug) continue;
            try {
                const item = await this.fetchDetail(slug);
                if (item) list.push(item);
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
        let url = "";
        if (/^https?:\/\//i.test(target)) {
            url = normalizeUrl(target);
        } else {
            const slug = normalizeSlug(target);
            if (!slug) return { parse: 0, jx: 0, msg: "无效播放地址" };
            const data = await this.tsRequest({
                q: "*",
                query_by: "title",
                filter_by: DEFAULT_FILTER + " && slug:=`" + escapeFilterValue(slug) + "`",
                per_page: 1,
                page: 1,
                include_fields: "slug,title,trailer",
            });
            if (!data || !Array.isArray(data.hits)) throw new Error("TypeSense 返回格式错误");
            if (!data.hits.length) return { parse: 0, jx: 0, msg: "未找到影片: " + slug };
            const doc = data.hits[0] && data.hits[0].document;
            url = normalizeUrl(doc && doc.trailer);
            if (!url) return { parse: 0, jx: 0, msg: "该影片暂无预告片（正片需在 freeones.com 购买）" };
        }
        if (!url) return { parse: 0, jx: 0, msg: "无效播放地址" };
        return {
            parse: 0,
            jx: 0,
            url: url,
            header: {
                "User-Agent": UA,
                "Referer": this.site + "/",
            },
        };
    }
}
