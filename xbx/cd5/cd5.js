// FongMi / OK影视 / 影视仓 QuickJS Spider
// 目标站点：https://cd5zbd.life/（Nuxt SPA，同源 JSON API：/movies/*）
// 仅实现公开页面解析；站内内容与版权归原站点所有。
import { Spider, page } from "catvod";
const SITE = "https://cd5zbd.life";
const REQUEST_TIMEOUT = 20000;
const MOVIE_PAGE_SIZE = 30;
const SERIES_PAGE_SIZE = 20;
const HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9",
};
const SETTING_COOKIE = "setting://cookie";
const PREVIEWS = {};
let MEM_COOKIE = "";
function isSettingId(value) {
    return /^setting:\/\//i.test(clean(value));
}
function maskCookie(value) {
    const text = clean(value);
    if (!text) return "";
    return text.length <= 14 ? text : text.slice(0, 8) + "…" + text.slice(-4);
}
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
        .replace(/&#0*38;/gi, "&");
}
function absoluteUrl(site, value) {
    let url = decodeEntities(clean(value));
    if (!url) return "";
    if (url.startsWith("//")) return "https:" + url;
    if (/^https?:\/\//i.test(url)) return url;
    if (url.startsWith("/")) return site + url;
    return "";
}
function mapMovie(item) {
    return {
        vod_id: "movie:" + String(item.id),
        vod_name: clean(item.title),
        vod_pic: absoluteUrl("", item.backdrop_path) || absoluteUrl("", item.poster_path),
        vod_remarks: clean(item.creater_date),
    };
}
function mapSeries(item) {
    const count = parseInt(item.episodeCount, 10) || 0;
    const remarks = count > 0 ? (Number(item.ended) === 1 ? "全" + count + "集" : count + "集") : "";
    return {
        vod_id: "series:" + String(item.id),
        vod_name: clean(item.title),
        vod_pic: absoluteUrl("", item.backdrop_path) || absoluteUrl("", item.poster_path),
        vod_remarks: remarks,
    };
}
export default class Cd5 extends Spider {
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
        this.baseCookie = clean(this.options.cookie);
        this.cookie = this.baseCookie;
        let saved = "";
        try {
            saved = clean(this.local.get("cookie"));
        } catch (error) {
            saved = MEM_COOKIE;
        }
        if (saved) this.cookie = saved;
        this.headers = Object.assign({}, HEADERS);
        this.headers["Referer"] = this.site + "/";
        if (this.options.ua) this.headers["User-Agent"] = String(this.options.ua);
        this.channels = null;
        this.tags = null;
    }
    hasLoginCookie() {
        return clean(this.cookie).length > 0;
    }
    settingItem() {
        const has = this.hasLoginCookie();
        return {
            vod_id: SETTING_COOKIE,
            vod_name: "登录 Cookie",
            vod_pic: "",
            vod_remarks: has ? "已设置（点开修改）" : "未设置（点开填写）",
        };
    }
    settingDetailItem() {
        const has = this.hasLoginCookie();
        const state = has ? "已设置：" + maskCookie(this.cookie) : "未设置（游客只能看预览，正片需会员登录）";
        return {
            vod_id: SETTING_COOKIE,
            vod_name: "登录 Cookie",
            vod_pic: "",
            vod_content: "用途：把浏览器登录 " + this.site + " 后的 Cookie 粘贴进来，保存后即可播放正片。\n操作：点下方「填写登录 Cookie」粘贴并保存即生效；再点「清除登录 Cookie」恢复游客。\n当前：" + state,
            vod_remarks: has ? "已设置" : "未设置",
            vod_play_from: "设置",
            vod_play_url: "填写登录 Cookie$" + SETTING_COOKIE + "/input#清除登录 Cookie$" + SETTING_COOKIE + "/clear",
        };
    }
    async handleSettingAction(action) {
        if (/\/clear$/i.test(action)) {
            MEM_COOKIE = "";
            try {
                this.local.delete("cookie");
            } catch (error) {
                // 无 local 时只清内存
            }
            this.cookie = this.baseCookie || "";
            return { parse: 0, jx: 0, msg: "已清除登录 Cookie，恢复为游客" };
        }
        if (typeof this.dialog !== "function") return { parse: 0, jx: 0, msg: "当前 App 不支持对话框，无法输入 Cookie" };
        let result;
        try {
            result = await this.dialog({
                title: "登录 Cookie",
                message: "粘贴浏览器登录 " + this.site + " 后的 Cookie（整段粘贴，含登录状态）。保存后立即生效。",
                inputs: [{
                    name: "cookie",
                    label: "Cookie",
                    type: "textarea",
                    value: this.hasLoginCookie() ? String(this.cookie) : "",
                    helperText: "浏览器开发者工具 → Network → 请求头 Cookie 整段复制",
                    maxLength: 8000,
                }],
                buttons: [
                    { id: "save", label: "保存" },
                    { id: "cancel", label: "取消" },
                ],
            });
        } catch (error) {
            return { parse: 0, jx: 0, msg: "打开对话框失败：" + (error && error.message ? error.message : error) };
        }
        if (!result) return { parse: 0, jx: 0, msg: "已取消" };
        const value = clean(result.values && result.values.cookie);
        if (clean(result.button) !== "save" || !value) return { parse: 0, jx: 0, msg: "已取消，Cookie 未改变" };
        this.cookie = value;
        MEM_COOKIE = value;
        try {
            this.local.set("cookie", value);
        } catch (error) {
            // 无 local 时仅当前会话生效
        }
        return { parse: 0, jx: 0, msg: "已保存登录 Cookie（" + value.length + " 字符），重新进入可看正片" };
    }
    async requestJson(path, method, payload) {
        const headers = Object.assign({}, this.headers);
        if (this.cookie) headers["Cookie"] = this.cookie;
        const options = {
            method: method || "GET",
            headers: headers,
            timeout: REQUEST_TIMEOUT,
            callTimeout: REQUEST_TIMEOUT + 10000,
        };
        if (payload != null) {
            headers["Content-Type"] = "application/json; charset=utf-8";
            options.body = JSON.stringify(payload);
        }
        const response = await this.net.req(this.site + path, options);
        if (response.error) throw new Error(String(response.error));
        const code = Number(response.code) || 0;
        if (code < 200 || code >= 300) throw new Error("HTTP " + code);
        if (response.content && typeof response.content === "object") return response.content;
        const text = String(response.content == null ? "" : response.content).trim();
        if (!text) throw new Error("接口返回为空");
        try {
            return JSON.parse(text);
        } catch (error) {
            throw new Error("接口返回非 JSON（可能被站点风控拦截）");
        }
    }
    async getChannels() {
        if (!this.channels) {
            const data = await this.requestJson("/movies/channel", "GET", null);
            if (!Array.isArray(data)) throw new Error("频道接口格式错误");
            this.channels = data
                .filter((item) => item && item.ID != null)
                .map((item) => ({ id: String(item.ID), name: clean(item.Name) || String(item.ID) }));
        }
        return this.channels;
    }
    async getTags() {
        if (!this.tags) {
            const data = await this.requestJson("/movies/class", "POST", { page: 1 });
            const rows = data && Array.isArray(data.Class) ? data.Class : null;
            if (!rows) throw new Error("标签接口格式错误");
            this.tags = rows
                .map((item) => ({ id: String(item.id), name: clean(item.name) }))
                .filter((item) => item.id && item.name);
        }
        return this.tags;
    }
    parseMovies(data) {
        if (!data || !Array.isArray(data.Movies)) throw new Error("影片接口格式错误");
        for (const item of data.Movies) {
            if (item && item.id != null && item.preview) PREVIEWS[String(item.id)] = String(item.preview);
        }
        return data.Movies.filter((item) => item && item.id != null).map(mapMovie);
    }
    async homeContent(filter) {
        const channels = await this.getChannels();
        const classes = channels.map((item) => ({ type_id: "ch_" + item.id, type_name: item.name }));
        classes.push({ type_id: "series", type_name: "短剧" });
        classes.push({ type_id: "tags", type_name: "标签" });
        classes.push({ type_id: "settings", type_name: "设置" });
        if (!filter) return { class: classes };
        const tags = await this.getTags();
        const filters = {
            tags: [
                {
                    key: "tag",
                    name: "标签",
                    value: tags.map((item) => ({ n: item.name, v: item.id })),
                },
            ],
        };
        return { class: classes, filters: filters };
    }
    async homeVideoContent() {
        const data = await this.requestJson("/movies/lists", "POST", { page: 1, type: 1 });
        return { list: this.parseMovies(data) };
    }
    async categoryContent(tid, pg, filter, extend) {
        const typeId = String(tid == null ? "" : tid);
        const pageNo = Math.max(1, parseInt(pg, 10) || 1);
        if (typeId === "settings") {
            return { page: 1, pagecount: 1, limit: 1, list: [this.settingItem()] };
        }
        let selected = {};
        if (extend && typeof extend === "object") selected = extend;
        else if (typeof extend === "string" && extend.trim()) {
            try {
                selected = JSON.parse(extend) || {};
            } catch (error) {
                selected = {};
            }
        }
        if (typeId === "series") {
            const data = await this.requestJson("/movies/series-list", "POST", {
                page: pageNo,
                size: SERIES_PAGE_SIZE,
                keyword: "",
            });
            if (!data || !Array.isArray(data.Series)) throw new Error("短剧接口格式错误");
            return {
                list: data.Series.filter((item) => item && item.id != null).map(mapSeries),
                page: pageNo,
                pagecount: positiveInt(data.PageCount, 1),
                limit: SERIES_PAGE_SIZE,
            };
        }
        if (typeId === "tags") {
            const tags = await this.getTags();
            const wanted = clean(selected.tag);
            let tagId = "";
            for (const item of tags) {
                if (item.id === wanted) tagId = item.id;
            }
            if (!tagId && tags.length) tagId = tags[0].id;
            if (!tagId) return page([], pageNo, MOVIE_PAGE_SIZE);
            const data = await this.requestJson("/movies/lists", "POST", { page: pageNo, type: 2, id: [tagId] });
            return {
                list: this.parseMovies(data),
                page: pageNo,
                pagecount: positiveInt(data.PageCount, 1),
                limit: MOVIE_PAGE_SIZE,
            };
        }
        if (typeId.startsWith("ch_")) {
            const wantedChannel = typeId.slice(3);
            const channels = await this.getChannels();
            let channelId = null;
            for (const item of channels) {
                if (item.id === wantedChannel) channelId = item.id;
            }
            if (channelId == null) return page([], pageNo, MOVIE_PAGE_SIZE);
            const data = await this.requestJson("/movies/lists", "POST", { page: pageNo, type: 1, id: [channelId] });
            return {
                list: this.parseMovies(data),
                page: pageNo,
                pagecount: positiveInt(data.PageCount, 1),
                limit: MOVIE_PAGE_SIZE,
            };
        }
        return page([], pageNo, MOVIE_PAGE_SIZE);
    }
    async searchContent(key, quick, pg = "1") {
        const keyword = clean(key);
        const pageNo = Math.max(1, parseInt(pg, 10) || 1);
        if (!keyword) return page([], pageNo, MOVIE_PAGE_SIZE);
        const data = await this.requestJson("/movies/lists", "POST", { page: pageNo, keyword: keyword });
        return {
            list: this.parseMovies(data),
            page: pageNo,
            pagecount: positiveInt(data.PageCount, 1),
            limit: MOVIE_PAGE_SIZE,
        };
    }
    async fetchMovieDetail(movieId) {
        const data = await this.requestJson("/movies/content", "POST", { id: movieId });
        if (!data || !clean(data.Name)) throw new Error("详情解析失败: " + movieId);
        const tags = [];
        if (data.Channel && clean(data.Channel.Name)) tags.push(clean(data.Channel.Name));
        for (const item of Array.isArray(data.Class) ? data.Class : []) {
            if (clean(item && item.Name)) tags.push(clean(item.Name));
        }
        const actors = (Array.isArray(data.Actor) ? data.Actor : []).map((item) => clean(item && item.Name)).filter((name) => name);
        const yearMatch = /(20\d{2})/.exec(clean(data.CreateTime));
        const previewUrl = PREVIEWS[String(movieId)] || "";
        return {
            vod_id: "movie:" + movieId,
            vod_name: clean(data.Name),
            vod_pic: absoluteUrl(this.site, data.CoverImg || data.Img || ""),
            vod_year: yearMatch ? yearMatch[1] : "",
            vod_actor: actors.join(" / "),
            vod_content: clean(data.Description),
            vod_remarks: clean(data.Channel && data.Channel.Name) || clean(data.CreateTime),
            type_name: tags.join(" / "),
            vod_play_from: "线路1",
            vod_play_url: previewUrl
                ? "正片$movie:" + movieId + "#预览$" + previewUrl
                : "正片$movie:" + movieId,
        };
    }
    async fetchSeriesDetail(seriesId) {
        const data = await this.requestJson("/movies/series-info", "POST", { id: seriesId });
        if (!data || !clean(data.Name)) throw new Error("详情解析失败: " + seriesId);
        const episodes = Array.isArray(data.Episodes) ? data.Episodes : [];
        const values = [];
        const seen = new Set();
        for (const item of episodes) {
            const cidRaw = clean(item && item.Cid);
            if (!cidRaw) continue;
            const index = parseInt(item.Episode, 10);
            let name = clean(item.Name).replace(/[$#]/g, " ");
            if (!name) name = Number.isFinite(index) && index > 0 ? "第" + index + "集" : "正片";
            const value = "series:" + String(data.MovieID || seriesId) + ":" + encodeURIComponent(cidRaw);
            if (seen.has(value)) continue;
            seen.add(value);
            values.push(name + "$" + value);
        }
        if (!values.length) throw new Error("暂无可用剧集: " + seriesId);
        const count = parseInt(data.EpisodeCount, 10) || episodes.length;
        const remarks = Number(data.Ended) === 1 ? "全" + count + "集" : count + "集";
        const tags = [];
        if (data.Channel && clean(data.Channel.Name)) tags.push(clean(data.Channel.Name));
        for (const item of Array.isArray(data.Class) ? data.Class : []) {
            if (clean(item && item.Name)) tags.push(clean(item.Name));
        }
        const actors = (Array.isArray(data.Actor) ? data.Actor : []).map((item) => clean(item && item.Name)).filter((name) => name);
        const yearMatch = /(20\d{2})/.exec(clean(data.CreateTime));
        return {
            vod_id: "series:" + String(data.MovieID || seriesId),
            vod_name: clean(data.Name),
            vod_pic: absoluteUrl(this.site, data.CoverImg || data.Img || ""),
            vod_year: yearMatch ? yearMatch[1] : "",
            vod_actor: actors.join(" / "),
            vod_content: clean(data.Description),
            vod_remarks: remarks,
            type_name: tags.join(" / "),
            vod_play_from: "线路1",
            vod_play_url: values.join("#"),
        };
    }
    async detailContent(ids) {
        const values = Array.isArray(ids) ? ids : [ids];
        if (values.length && isSettingId(values[0])) return { list: [this.settingDetailItem()] };
        const list = [];
        let firstError = null;
        for (const value of values) {
            const raw = clean(value);
            if (!raw) continue;
            try {
                let item = null;
                if (raw.startsWith("series:")) {
                    const id = raw.slice(7).trim();
                    if (id) item = await this.fetchSeriesDetail(id);
                } else {
                    const id = raw.startsWith("movie:") ? raw.slice(6).trim() : raw;
                    if (/^\d+$/.test(id)) item = await this.fetchMovieDetail(id);
                }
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
        if (isSettingId(target)) return await this.handleSettingAction(target);
        if (/^https?:\/\//i.test(target)) {
            return {
                parse: 0,
                jx: 0,
                url: target,
                header: { "User-Agent": this.headers["User-Agent"], "Referer": this.site + "/" },
            };
        }
        let data;
        if (target.startsWith("movie:")) {
            const movieId = target.slice(6).trim();
            if (!/^\d+$/.test(movieId)) return { parse: 0, jx: 0, msg: "无效播放地址" };
            data = await this.requestJson("/movies/video", "POST", { id: movieId, type: 1 });
        } else if (target.startsWith("series:")) {
            const parts = target.split(":");
            const movieId = clean(parts[1]);
            let cid = parts.slice(2).join(":");
            try {
                cid = decodeURIComponent(cid);
            } catch (error) {
                cid = clean(cid);
            }
            cid = clean(cid);
            if (!movieId || !cid) return { parse: 0, jx: 0, msg: "无效播放地址" };
            data = await this.requestJson("/movies/series-play", "POST", { id: movieId, cid: cid, type: 1 });
        } else {
            return { parse: 0, jx: 0, msg: "无效播放地址" };
        }
        if (!data) throw new Error("播放接口返回为空");
        if (Number(data.Result) === 1) {
            const url = absoluteUrl("", data.Message);
            if (!url) throw new Error("播放地址无效");
            return {
                parse: 0,
                jx: 0,
                url: url,
                header: {
                    "User-Agent": this.headers["User-Agent"],
                    "Referer": this.site + "/",
                },
            };
        }
        const code = clean(data.Code);
        let msg = clean(data.Message) || "播放失败";
        if (code === "AUTH" || code === "C000001" || code === "0000001" || /登入|登录/.test(msg)) {
            msg = this.cookie ? "登录已失效：请到分类「设置 → 登录 Cookie」更新（" + msg + "）" : "需要会员登录：请到分类「设置 → 登录 Cookie」填写网站 Cookie";
        } else if (code === "B000001" || /參數格式錯誤|参数格式错误/.test(msg)) {
            msg = this.cookie ? "播放失败：Cookie 可能无效或已过期，请到「设置 → 登录 Cookie」更新（" + msg + "）" : "需要会员登录：请到分类「设置 → 登录 Cookie」填写会员 Cookie（" + msg + "）";
        } else if (code) {
            msg = msg + " [" + code + "]";
        }
        return { parse: 0, jx: 0, msg: msg };
    }
}
