// FongMi / OK影视 / 影视仓 QuickJS Spider
// 目标站点：https://91porn.fans/
// 站点为 Angular/Ionic 单页应用；页面数据来自 POST <api-host>/js。
// 请求体把路由路径放在 url 字段中，响应通常是 {"r":"<CryptoJS AES>"}。
// 本文件只解析站点公开接口，不绕过登录、付费或版权保护。

import { Spider, htmlQuery } from "catvod";

const DEFAULT_SITE = "https://91porn.fans";
const FALLBACK_SITE = "https://91porn.fan";
const APP_VERSION = "260901";
const PAGE_SIZE = 24;
const REQUEST_TIMEOUT = 30000;
const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";
const API_HOSTS = [
    "https://v2.cdn199.com",
    "https://v2.kekecdn.net",
    "https://v2.luchu.org",
    "https://v2.madou.ws",
    "https://v2.papapa.biz",
    "https://v2.xiaoshuo.info",
    "https://v2.xiaoshuo.la",
];

const CLASSES = [
    { type_id: "home_hot_8", type_name: "推荐" },
    { type_id: "hot", type_name: "热门" },
    { type_id: "recent", type_name: "最新" },
    { type_id: "month_hot", type_name: "月榜" },
    { type_id: "10mins", type_name: "10分钟+" },
    { type_id: "av", type_name: "高清" },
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
        .replace(/&gt;/g, ">");
}

function stripSite(value) {
    let site = clean(value).replace(/\/+$/, "");
    if (!/^https?:\/\//i.test(site)) site = "https://" + site;
    return site.replace(/\/+$/, "");
}

function hostOf(site) {
    const match = /^https?:\/\/([^/]+)/i.exec(String(site || ""));
    return match ? match[1].replace(/^www\./i, "") : "91porn.fans";
}

function absoluteUrl(value, site) {
    const url = clean(decodeEntities(value));
    if (!url) return "";
    if (/^https?:\/\//i.test(url)) return url;
    if (url.startsWith("//")) return "https:" + url;
    if (url.startsWith("/")) return site + url;
    return site + "/" + url;
}

function firstThumb(value) {
    if (!value) return "";
    if (Array.isArray(value)) {
        for (const item of value) {
            if (typeof item === "string" && /^https?:\/\//i.test(item)) return item;
            if (typeof item === "string" && item.startsWith("//")) return "https:" + item;
            if (item && typeof item === "object") {
                const nested = item.url || item.src || item.thumbnail;
                if (typeof nested === "string" && nested) return nested;
            }
        }
        return "";
    }
    if (typeof value === "object") {
        const nested = value.url || value.src || value.thumbnail;
        if (typeof nested === "string" && nested) return nested;
    }
    const text = String(value);
    const match = /https?:\/\/[^"'\\\s]+/i.exec(text);
    return match ? match[0] : "";
}

function formatDuration(value) {
    if (value == null || value === "") return "";
    if (typeof value === "number" || /^\d+(\.\d+)?$/.test(String(value).trim())) {
        const total = Math.max(0, Math.round(Number(value)));
        const h = Math.floor(total / 3600);
        const m = Math.floor((total % 3600) / 60);
        const s = total % 60;
        const mm = (m < 10 ? "0" : "") + m;
        const ss = (s < 10 ? "0" : "") + s;
        return h > 0 ? h + ":" + mm + ":" + ss : mm + ":" + ss;
    }
    return clean(value);
}

// ---------- MD5 ----------
const MD5_K = new Array(64);
for (let i = 0; i < 64; i++) MD5_K[i] = Math.floor(Math.abs(Math.sin(i + 1)) * 4294967296) >>> 0;
const MD5_S = [
    7, 12, 17, 22, 7, 12, 17, 22, 7, 12, 17, 22, 7, 12, 17, 22,
    5, 9, 14, 20, 5, 9, 14, 20, 5, 9, 14, 20, 5, 9, 14, 20,
    4, 11, 16, 23, 4, 11, 16, 23, 4, 11, 16, 23, 4, 11, 16, 23,
    6, 10, 15, 21, 6, 10, 15, 21, 6, 10, 15, 21, 6, 10, 15, 21,
];

function rotl32(x, c) {
    return ((x << c) | (x >>> (32 - c))) >>> 0;
}

function md5Bytes(input) {
    const msg = Array.from(input);
    const bitLen = msg.length * 8;
    msg.push(0x80);
    while (msg.length % 64 !== 56) msg.push(0);
    for (let i = 0; i < 8; i++) msg.push(Math.floor(bitLen / Math.pow(2, 8 * i)) & 255);

    let a0 = 0x67452301;
    let b0 = 0xefcdab89;
    let c0 = 0x98badcfe;
    let d0 = 0x10325476;

    for (let off = 0; off < msg.length; off += 64) {
        const m = new Array(16);
        for (let i = 0; i < 16; i++) {
            m[i] = (msg[off + 4 * i] | (msg[off + 4 * i + 1] << 8) | (msg[off + 4 * i + 2] << 16) | (msg[off + 4 * i + 3] << 24)) >>> 0;
        }
        let a = a0;
        let b = b0;
        let c = c0;
        let d = d0;
        for (let i = 0; i < 64; i++) {
            let f;
            let g;
            if (i < 16) {
                f = (b & c) | (~b & d);
                g = i;
            } else if (i < 32) {
                f = (d & b) | (~d & c);
                g = (5 * i + 1) % 16;
            } else if (i < 48) {
                f = b ^ c ^ d;
                g = (3 * i + 5) % 16;
            } else {
                f = c ^ (b | ~d);
                g = (7 * i) % 16;
            }
            const tmp = d;
            d = c;
            c = b;
            b = (b + rotl32((a + f + MD5_K[i] + m[g]) >>> 0, MD5_S[i])) >>> 0;
            a = tmp;
        }
        a0 = (a0 + a) >>> 0;
        b0 = (b0 + b) >>> 0;
        c0 = (c0 + c) >>> 0;
        d0 = (d0 + d) >>> 0;
    }

    const out = [];
    for (const word of [a0, b0, c0, d0]) {
        for (let i = 0; i < 4; i++) out.push((word >>> (8 * i)) & 255);
    }
    return out;
}

// ---------- AES-256-CBC / PKCS7 ----------
const SBOX = [
    0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
    0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
    0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
    0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
    0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
    0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
    0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
    0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
    0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
    0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
    0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
    0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
    0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
    0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
    0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
    0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16,
];
const INV_SBOX = new Array(256);
for (let i = 0; i < 256; i++) INV_SBOX[SBOX[i]] = i;

function gmul(a, b) {
    let p = 0;
    for (let i = 0; i < 8; i++) {
        if (b & 1) p ^= a;
        const hi = a & 0x80;
        a = (a << 1) & 0xff;
        if (hi) a ^= 0x1b;
        b >>= 1;
    }
    return p;
}

const M9 = new Array(256);
const M11 = new Array(256);
const M13 = new Array(256);
const M14 = new Array(256);
for (let i = 0; i < 256; i++) {
    M9[i] = gmul(i, 9);
    M11[i] = gmul(i, 11);
    M13[i] = gmul(i, 13);
    M14[i] = gmul(i, 14);
}

function xtime(value) {
    return ((value << 1) ^ ((value & 0x80) ? 0x1b : 0)) & 0xff;
}

function subWord(value) {
    return (SBOX[(value >>> 24) & 255] << 24)
        | (SBOX[(value >>> 16) & 255] << 16)
        | (SBOX[(value >>> 8) & 255] << 8)
        | SBOX[value & 255];
}

function rotWord(value) {
    return ((value << 8) | (value >>> 24)) >>> 0;
}

function keyExpansion(key) {
    const nk = key.length / 4;
    const nr = nk + 6;
    const total = 4 * (nr + 1);
    const w = new Array(total);
    for (let i = 0; i < nk; i++) {
        w[i] = ((key[4 * i] << 24) | (key[4 * i + 1] << 16) | (key[4 * i + 2] << 8) | key[4 * i + 3]) >>> 0;
    }
    let rcon = 1;
    for (let i = nk; i < total; i++) {
        let temp = w[i - 1];
        if (i % nk === 0) {
            temp = (subWord(rotWord(temp)) ^ (rcon << 24)) >>> 0;
            rcon = xtime(rcon);
        } else if (nk > 6 && i % nk === 4) {
            temp = subWord(temp);
        }
        w[i] = (w[i - nk] ^ temp) >>> 0;
    }
    return { w: w, nr: nr };
}

function addRoundKey(state, w, round) {
    for (let c = 0; c < 4; c++) {
        const value = w[round * 4 + c];
        state[4 * c] ^= (value >>> 24) & 255;
        state[4 * c + 1] ^= (value >>> 16) & 255;
        state[4 * c + 2] ^= (value >>> 8) & 255;
        state[4 * c + 3] ^= value & 255;
    }
}

function invShiftRows(state) {
    for (let r = 1; r < 4; r++) {
        const row = [state[r], state[4 + r], state[8 + r], state[12 + r]];
        for (let c = 0; c < 4; c++) state[4 * c + r] = row[(c - r + 4) % 4];
    }
}

function invSubBytes(state) {
    for (let i = 0; i < 16; i++) state[i] = INV_SBOX[state[i]];
}

function invMixColumns(state) {
    for (let c = 0; c < 4; c++) {
        const i = 4 * c;
        const a0 = state[i];
        const a1 = state[i + 1];
        const a2 = state[i + 2];
        const a3 = state[i + 3];
        state[i] = M14[a0] ^ M11[a1] ^ M13[a2] ^ M9[a3];
        state[i + 1] = M9[a0] ^ M14[a1] ^ M11[a2] ^ M13[a3];
        state[i + 2] = M13[a0] ^ M9[a1] ^ M14[a2] ^ M11[a3];
        state[i + 3] = M11[a0] ^ M13[a1] ^ M9[a2] ^ M14[a3];
    }
}

function aesDecryptBlock(block, w, nr) {
    const state = block.slice();
    addRoundKey(state, w, nr);
    for (let round = nr - 1; round >= 1; round--) {
        invShiftRows(state);
        invSubBytes(state);
        addRoundKey(state, w, round);
        invMixColumns(state);
    }
    invShiftRows(state);
    invSubBytes(state);
    addRoundKey(state, w, 0);
    return state;
}

const B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

function base64ToBytes(value) {
    const text = String(value || "").replace(/[^A-Za-z0-9+/=]/g, "");
    const out = [];
    for (let i = 0; i < text.length; i += 4) {
        const a = B64.indexOf(text.charAt(i));
        const b = B64.indexOf(text.charAt(i + 1));
        const c = B64.indexOf(text.charAt(i + 2));
        const d = B64.indexOf(text.charAt(i + 3));
        out.push((a << 2) | (b >> 4));
        if (c >= 0) out.push(((b & 15) << 4) | (c >> 2));
        if (d >= 0) out.push(((c & 3) << 6) | d);
    }
    return out;
}

function asciiBytes(value) {
    const out = [];
    for (let i = 0; i < String(value).length; i++) out.push(String(value).charCodeAt(i) & 255);
    return out;
}

function utf8Decode(bytes) {
    let out = "";
    let i = 0;
    while (i < bytes.length) {
        const b0 = bytes[i++];
        if (b0 < 0x80) {
            out += String.fromCharCode(b0);
        } else if (b0 >= 0xc2 && b0 <= 0xdf && i < bytes.length) {
            const b1 = bytes[i++];
            out += String.fromCharCode(((b0 & 31) << 6) | (b1 & 63));
        } else if (b0 >= 0xe0 && b0 <= 0xef && i + 1 < bytes.length) {
            const b1 = bytes[i++];
            const b2 = bytes[i++];
            out += String.fromCharCode(((b0 & 15) << 12) | ((b1 & 63) << 6) | (b2 & 63));
        } else if (b0 >= 0xf0 && b0 <= 0xf4 && i + 2 < bytes.length) {
            const b1 = bytes[i++];
            const b2 = bytes[i++];
            const b3 = bytes[i++];
            let cp = ((b0 & 7) << 18) | ((b1 & 63) << 12) | ((b2 & 63) << 6) | (b3 & 63);
            cp -= 0x10000;
            out += String.fromCharCode(0xd800 + (cp >> 10), 0xdc00 + (cp & 1023));
        } else {
            out += String.fromCharCode(b0);
        }
    }
    return out;
}

// CryptoJS AES.encrypt(JSON, passphrase) 的 OpenSSL 兼容格式：
// base64("Salted__" + 8 字节 salt + ciphertext)，密钥/IV 来自 EVP_BytesToKey(MD5, 1 iter)。
function decryptCryptoJs(cipherBase64, password) {
    const raw = base64ToBytes(cipherBase64);
    if (raw.length < 32) return "";
    const magic = String.fromCharCode(raw[0], raw[1], raw[2], raw[3], raw[4], raw[5], raw[6], raw[7]);
    if (magic !== "Salted__") return "";
    const salt = raw.slice(8, 16);
    const cipher = raw.slice(16);
    if (!cipher.length || cipher.length % 16 !== 0) return "";
    const pass = asciiBytes(password || "xxx");
    let previous = [];
    let material = [];
    for (let i = 0; i < 3; i++) {
        previous = md5Bytes(previous.concat(pass, salt));
        material = material.concat(previous);
    }
    const key = material.slice(0, 32);
    const iv = material.slice(32, 48);
    const expansion = keyExpansion(key);
    const plain = [];
    let prevBlock = iv;
    for (let offset = 0; offset < cipher.length; offset += 16) {
        const block = cipher.slice(offset, offset + 16);
        const decrypted = aesDecryptBlock(block, expansion.w, expansion.nr);
        for (let i = 0; i < 16; i++) plain.push(decrypted[i] ^ prevBlock[i]);
        prevBlock = block;
    }
    let pad = plain[plain.length - 1];
    if (!(pad >= 1 && pad <= 16)) pad = 0;
    return utf8Decode(plain.slice(0, plain.length - pad));
}

function parseApiContent(content) {
    let parsed = content;
    if (typeof content === "string") {
        const text = content.trim();
        if (!text) return null;
        try {
            parsed = JSON.parse(text);
        } catch (error) {
            return null;
        }
    }
    if (!parsed || typeof parsed !== "object") return null;
    if (parsed.blocked) throw new Error("API blocked");
    if (typeof parsed.r === "string") {
        const decrypted = decryptCryptoJs(parsed.r, "xxx");
        if (!decrypted) throw new Error("API decrypt failed");
        return JSON.parse(decrypted);
    }
    if (parsed.data != null) return parsed.data;
    return parsed;
}

function parseVideoId(value) {
    const text = clean(value);
    if (!text) return "";
    const pathMatch = /\/video\/([^/?#]+)/i.exec(text);
    if (pathMatch) return pathMatch[1];
    const embedMatch = /\/embed\/([^/?#]+)/i.exec(text);
    if (embedMatch) return embedMatch[1];
    return text.replace(/^\/+/, "");
}

function parseList(data, site) {
    let rows = data;
    if (data && !Array.isArray(data)) rows = data.list || data.videos || data.data || [];
    if (!Array.isArray(rows)) return [];
    const output = [];
    const seen = new Set();
    for (const row of rows) {
        if (!row || typeof row !== "object") continue;
        const id = clean(row.id != null ? row.id : (row._id != null ? row._id : row.vId));
        if (!id || seen.has(id)) continue;
        const title = clean(row.title || row.title_en) || "视频 " + id;
        const pic = absoluteUrl(firstThumb(row.thumbnails) || firstThumb(row.thumbnail), site) || absoluteUrl(row.pic, site || "");
        const duration = formatDuration(row.durationStr != null ? row.durationStr : row.duration);
        seen.add(id);
        output.push({
            vod_id: id,
            vod_name: title,
            vod_pic: pic,
            vod_remarks: duration,
        });
    }
    return output;
}

class Porn91 extends Spider {
    constructor() {
        super();
        this.site = DEFAULT_SITE;
        this.apiHosts = API_HOSTS.slice();
        this.maxPage = 0;
        this.deviceInfo = {};
        this.theLink = "novaluenull";
        this.uuid = "novalue";
        this.version = APP_VERSION;
        this.auth = "";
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
        if (config.theLink) this.theLink = String(config.theLink);
        if (config.uuid) this.uuid = String(config.uuid);
        if (config.version) this.version = String(config.version);
        if (config.auth != null) this.auth = String(config.auth);
        if (config.deviceInfo && typeof config.deviceInfo === "object") this.deviceInfo = config.deviceInfo;
        if (Array.isArray(config.apiHosts) && config.apiHosts.length) {
            this.apiHosts = config.apiHosts.map(stripSite).filter(Boolean);
        } else if (config.apiHost) {
            const custom = stripSite(config.apiHost);
            this.apiHosts = [custom].concat(API_HOSTS.filter(function (item) { return item !== custom; }));
        }
    }

    headers(referer) {
        return {
            "User-Agent": UA,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Content-Type": "application/json",
            "Origin": this.site,
            "Referer": referer || (this.site + "/"),
        };
    }

    async postApi(path, payload) {
        const app = hostOf(this.site);
        const fields = Object.assign({}, payload || {}, {
            deviceInfo: this.deviceInfo,
            app: app,
            isStandalone: false,
            theLink: this.theLink,
            uuid: this.uuid,
            url: path,
            version: this.version,
        });
        const body = JSON.stringify(fields);
        const headers = this.headers(this.site + "/");
        headers["Authorization"] = "Bearer " + (this.auth || "undefined");
        let lastError = "";
        for (const host of this.apiHosts) {
            const endpoint = host + "/js";
            for (const attempt of [
                { method: "POST", body: body },
                { method: "POST", data: body },
                { method: "POST", post: true, body: body },
            ]) {
                let response;
                try {
                    response = await this.net.req(endpoint, Object.assign({
                        headers: headers,
                        timeout: REQUEST_TIMEOUT,
                        callTimeout: REQUEST_TIMEOUT + 15000,
                    }, attempt));
                } catch (error) {
                    lastError = String(error);
                    continue;
                }
                if (!response || response.error) {
                    lastError = String((response && response.error) || "network");
                    continue;
                }
                if (response.code === 403) {
                    lastError = "HTTP 403";
                    break;
                }
                if (response.code < 200 || response.code >= 300) {
                    lastError = "HTTP " + response.code;
                    continue;
                }
                try {
                    const data = parseApiContent(response.content);
                    if (data != null) return data;
                    lastError = "empty response";
                } catch (error) {
                    lastError = String(error);
                }
            }
        }
        throw new Error(lastError || "API request failed");
    }

    async getPageCount() {
        if (this.maxPage > 0) return this.maxPage;
        try {
            const data = await this.postApi("/retrieveGlobal", {});
            const total = Number(data && (data.tvideosReadyCount || data.total || data.count));
            if (Number.isFinite(total) && total > 0) {
                this.maxPage = Math.ceil(total / PAGE_SIZE);
                return this.maxPage;
            }
        } catch (error) {
            // 全局统计失败时仍允许使用列表接口翻页。
        }
        return 9999;
    }

    async homeContent(filter) {
        const classes = CLASSES.map(function (item) {
            return { type_id: item.type_id, type_name: item.type_name };
        });
        return filter ? { class: classes, filters: {} } : { class: classes };
    }

    async homeVideoContent() {
        try {
            const data = await this.postApi("/sevenVideos?page=1&type=home_hot_8", {});
            return { list: parseList(data, this.site) };
        } catch (error) {
            return { list: [] };
        }
    }

    async categoryContent(type, page, filter, extend) {
        const current = Math.max(1, parseInt(page, 10) || 1);
        const typeId = clean(type) || "home_hot_8";
        const data = await this.postApi("/sevenVideos?page=" + current + "&type=" + encodeURIComponent(typeId), {});
        const list = parseList(data, this.site);
        const pagecount = await this.getPageCount();
        return {
            page: current,
            pagecount: pagecount,
            limit: PAGE_SIZE,
            total: 0,
            list: list,
        };
    }

    async searchContent(keyword, quick, page) {
        const current = Math.max(1, parseInt(page, 10) || 1);
        const key = clean(keyword);
        if (!key) return { page: current, pagecount: 1, limit: PAGE_SIZE, total: 0, list: [] };
        const data = await this.postApi("/searchSevenVideos", {
            page: current,
            keywords: key,
            filterCategory: "all",
            filterTimeInDays: "all",
            filterViews: "all",
            filterDurationInMins: "all",
            sortBy: "time",
            keywordLogic: "or",
        });
        const list = parseList(data, this.site);
        return {
            page: current,
            pagecount: list.length >= PAGE_SIZE ? 9999 : 1,
            limit: PAGE_SIZE,
            total: 0,
            list: list,
        };
    }

    async detailContent(ids) {
        const id = parseVideoId(Array.isArray(ids) ? ids[0] : ids);
        if (!id) return { list: [], msg: "缺少视频 ID" };
        try {
            const data = await this.postApi("/sevenVideos/" + encodeURIComponent(id), { url_search: "" });
            const item = data && data.video ? data.video : data;
            if (!item || typeof item !== "object") return { list: [], msg: "详情接口无数据" };

            let sources = item.m3u8s;
            if (!Array.isArray(sources)) sources = sources ? [sources] : [];
            if (!sources.length && item.m3u8) sources = [item.m3u8];
            const plays = [];
            for (let i = 0; i < sources.length; i++) {
                const url = absoluteUrl(sources[i], this.site);
                if (!url) continue;
                const label = sources.length > 1 ? "线路" + (i + 1) : "HD";
                plays.push(label + "$" + url);
            }
            if (!plays.length) return { list: [], msg: "未解析到播放地址" };

            const title = clean(item.title || item.title_en) || "视频 " + id;
            const thumb = absoluteUrl(firstThumb(item.thumbnails), this.site) || absoluteUrl(item.pic, this.site);
            const duration = formatDuration(item.durationStr != null ? item.durationStr : item.duration);
            const user = clean(item.user || item.user_en);
            const tags = clean(item.tags);
            const content = [];
            if (user) content.push("作者：" + user);
            if (tags) content.push("标签：" + tags);
            const created = clean(item.createdTime);
            const year = created ? created.slice(0, 4) : "";

            return {
                list: [{
                    vod_id: String(item.id != null ? item.id : id),
                    vod_name: title,
                    vod_pic: thumb,
                    vod_year: year,
                    vod_area: "日本",
                    vod_actor: user,
                    vod_content: content.length ? content.join("；") : title,
                    vod_remarks: duration,
                    type_name: "91Porn",
                    vod_play_from: "91Porn",
                    vod_play_url: plays.join("#"),
                }],
            };
        } catch (error) {
            return { list: [], msg: String(error) };
        }
    }

    playerContent(flag, id) {
        let url = clean(id);
        if (!/^https?:\/\//i.test(url)) {
            const match = /(https?:\/\/[^\s$#]+)/i.exec(url);
            url = match ? match[1] : "";
        }
        if (!url) return { parse: 0, jx: 0, msg: "无效播放地址" };
        return {
            parse: 0,
            jx: 0,
            url: url,
            header: {
                "User-Agent": UA,
                "Referer": this.site + "/",
                "Origin": this.site,
            },
        };
    }
}

export default Porn91;
