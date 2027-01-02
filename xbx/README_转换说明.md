# jar 爬虫 → Python 爬虫：XYQHiker 转换记录

来源：https://github.com/qist/tvbox （master 分支，2026-12 快照）
目标：把 `jar/XYQ.jar` 里的 `com.github.catvod.spider.XYQHiker` 转成 CatVodSpider 规范的 Python 爬虫。

## 一、 jar 的真实形态（重要前提）

`jar/*.jar` 不是「单个站点的爬虫」，而是 **整包 dex**（zip 里只有 `classes.dex` + MANIFEST，
由 TVBox/FongMi 用 DexClassLoader 加载）：

| jar | 大小 | spider 类数 | 被哪些配置引用 |
| --- | --- | --- | --- |
| spider.jar | 1.7 MB | 130 | dianshi.json、jsm.json |
| pg_spider.jar | 2.9 MB | 148 | 0825.json、9918.json、js.json |
| pg23_spider.jar | 2.4 MB | 154 | 99188.json |
| XYQ.jar | 385 KB | 37 | XYQ.json |
| custom_spider.jar | 262 KB | 40 | 0827.json |
| XBPQ_upgraded.jar | 647 KB | 15 | 0825.json |

所以「转一个 jar」= 选定其中一个类来转，本次按你的选择转 **XYQHiker**。

## 二、 转换流程（可复用到其它 jar）

1. 下载 jar → `unzip` 取出 `classes.dex`（本次 6 个 jar 已下到 `tmp/jars/`）。
2. 用 jadx 反编译 dex：`jadx -d out --no-res jars/XYQ.jar`（XYQ.jar 约 10 分钟，245 个类）。
   本机没有 JVM，先 `apk add openjdk17-jre-headless`。
3. 字符串被 R8 + 自定义 `JZU.d("HEX")` 混淆：hex 还原字节后与 `KEY="QrNKWf"` 循环异或、按 UTF-8 解码。
   解密脚本见 `scripts/decode_jzu.py`，可还原规则键名、UA 预设、嗅探关键词等 138 条常量。
4. 对照 `XYQHiker.java`（`ref/XYQHiker_decompiled.java`）与仓库 `XYQHiker/*.json` 规则文件，
   把引擎语义改写成 Python（`xyqhiker_spider.py`），网络全部走 `self.net`，入口同步 `def`。
5. 主机端用最小 net 适配器回放真实站点验证（见下文结果）。

## 三、 Java → Python 对应关系

| Java（jar 内） | Python（本文件） |
| --- | --- |
| `extends Spider`、`homeContent/detailContent/playerContent/searchContent` | 同名同步方法 |
| `okhttp` 请求 + `Response.body().string()` | `self.net.req(url, {headers, buffer, method, body})`，先查 `error` 再查 `code` |
| `JZU.d(hex)` 解出的 UA 预设（手机/电脑/苹果电脑/苹果手机） | `UA_ALIAS` + `_headers()` |
| 网页编码格式（非 UTF-8） | `buffer: 3` 取 bytes 后 `decode(charset)` |
| 规则 JSON（中文键 + 英文键两套） | `_r()` 同时查两套键名 |
| Jsoup 选择器（`&&` 链、`:has()`、`:contains()`、`:not()`、`,N` 索引、`[替换:a=>b]`、`!去前缀`、`'前缀'+选择器`、`||` 多备选） | `select()` / `extract()` / `_transform()` |
| 截取模式 0=JSON、1=HTML | `_mode()` + `_parse_json_list()` / `_parse_list()` |
| 手动嗅探（关键词/过滤词） | `_sniff()` |
| btwaf / 「检测中」验证页 | `_need_retry()` + `_btwaf()`，带 cookie 重试一次 |
| `[firstPage=URL]` 首页地址写法 | `_fill()` |
| 是/否、1/0 混用的开关 | `_flag()` |

## 四、 主机验证结果（真实请求）

| 站点 | 入口 | 结果 |
| --- | --- | --- |
| 河马短剧 kuaikaw.cn | homeContent | ✅ 分类「全部」+ 46 组筛选 |
| 河马短剧 | categoryContent | ✅ 10 条，标题/封面/角标（全47集）正确 |
| 河马短剧 | detailContent | ✅ 选集链接 `https://www.kuaikaw.cn/episode/...` |
| 河马短剧 | playerContent | ✅ 嗅探到真实 mp4：`.../621058851.720p.narrowv3.mp4`（需把规则的「是否开启手动嗅探」设为 是） |
| 可可影视 keke1.app | homeContent / categoryContent | ✅ 5 个分类；分类页解析出 18 条 |
| 影搜 yingso.fun | searchContent（JSON 模式） | ⚠️ 沙箱出口 IP 被站点 403 拒绝 |

验证用最小 net 适配器只实现了 `req/getUserAgent/page/proxyUrl`，未连库、未改任何站点数据。
**App 端（TVBox 里加载、缓存、实际起播）未验证**，需要你在电视/手机上导入实测。

## 五、 已知限制

- 站点侧问题（不是转换器 bug）：
  - 可可影视详情页插了伪装标题（3 个 `.v-item-title`，真标题在中间），规则 `.v-item-title,-1` 取到的是伪装项；
  - 巴士动漫 dm84.net 页面结构已改（`.v_list` 不在 HTML 里），规则失效；
  - 996影视 cs1369.com、农民影视 wwgz.cn 域名已无法解析；哔嘀影视 yjys02.com 返回反爬壳页；
  - 河马短剧的选集/搜索区块是前端渲染，规则只取到首集。
- 转换器未实现的 Java 分支：`分析MacPlayer` 的完整解析、OCR 嗅探（`OCR_API`）、图片代理、
  PushAgent / 阿里 token 相关逻辑（不属于站点爬取）。
- 规则里的总页数：这套规则引擎本身不解析总页数，Python 版按「本页不足 20 条即末页」交给 App 客户端分页。

## 六、 怎么用

1. 把 `xyqhiker_spider.py` 与 `xyqhiker_config.json` 放到 TVBox 可读目录（同一目录，config 的 `api` 是相对路径）。
2. `xyqhiker_config.json` 里已内置 3 个站点（河马短剧 / 可可影视 / 影搜），`ext` 直接内嵌规则 JSON。
3. 想加别的站点：把仓库 `XYQHiker/<站点>.json` 的内容粘进某个 site 的 `ext`，`api` 仍指向本文件即可。
   `ext` 也支持写规则文件 URL（例如 `http://127.0.0.1:9978/sub/XYQHiker/影搜.json`）。
4. 播放不出来的站点：先把规则里的「是否开启手动嗅探」改成 `是`（河马短剧原始规则是 `否`）。


---

# 追加：新6V（New6v）转换记录

第二个转换对象，同样来自 `jar/XYQ.jar`，但选的是**单站点硬编码爬虫** `com.github.catvod.spider.New6v`
（不是规则引擎）。选它的原因：jadx 反编译**零失败方法**，六个入口全部还原成功，可以逐行对照翻译。

## 站点与实现

- 站点：https://www.xb6v.com （新版6V电影，只有磁力/ed2k，没有在线播放源）
- 默认站点根 `http://www.xb6v.com`，`ext` 非空时覆盖（对应 Java `init(context, str)` 里的 `f105 = str`）
- 固定请求头：Chrome/94 那条 UA + Referer = 站点根

| 入口 | Java 行为 | Python 实现 |
| --- | --- | --- |
| homeContent | 首页 `ul#menus a`，type_id=href、type_name=文字，跳过「首页/最新/旧版」，filter 为真时回空 filters | 同名方法，`_select(html, "ul#menus a")` |
| categoryContent | 第 1 页 `{cateId}`，第 2 页起 `{cateId}index_{pg}.html`；tid 含 `.html` 直接返回空；extend 里的 `{key}` 先替换 | 同款模板与短路 |
| 列表条目 | `ul#post_container li` → 标题 `h2`、封面 `img@src`、简介 `.info_date`；标题含「《…》」走特判分支 | `_parse_list()`，特判分支保留 |
| 封面 | `m102()`：地址后拼 `@Headers={"User-Agent": ...}` | `_img()` 同款 |
| detailContent | 标题 `div#content>div>h1`、封面 `div#post_content img`、剧集 `div#post_content a[href^=magnet],a[href^=ed2k]`；ed2k 用 `\|file\|(.*?)\|`、magnet 用 `(^|&)dn=([^&]*)(&|$)` 取名（对 URL 解码后的 href） | 同名选择器 + `_unquote()`（按 UTF-8 解 %XX，对齐 `URLDecoder.decode`） |
| playerContent | `tvbox`/`ed2k:` 开头 → parse=0；其它 → parse=1 并带 UA 头 | 同款 |
| searchContent | POST `/e/search/index.php`，字段 show/tempid/tbname/mid/dopost/submit/keyboard | 先试 index.php，404 后回落站点实际使用的 `/e/search/so.php` |

## 主机验证结果（真实请求 xb6v.com）

| 入口 | 结果 |
| --- | --- |
| homeContent | ✅ 15 个分类（喜剧片/动作片/…/国剧/短剧/日韩剧/欧美剧/综艺），filters 为空对象 |
| categoryContent 第 1 页 | ✅ 条目唯一、标题正确（克里夫·布斯的惊险再冒险 / 铁达妮的号 / 案发现场2026），封面带 `@Headers=` |
| categoryContent 第 2 页 | ✅ 换页正常（神之乐团 / 拳拳慈母心 / 小春，屁股摇起来！） |
| detailContent | ✅ 标题、封面正确；磁力集名解出中文「克里夫·布斯的惊险再冒险.6v电影 地址发布页…」 |
| playerContent | ✅ magnet 原样交给 App（parse=0） |
| searchContent | ❌ 站点侧问题：`/e/search/index.php` 已 404，回落 `/e/search/so.php` 后所有关键词（科幻/铁达妮/隐瞒/喜剧/2026）都返回「没有搜索到相关的内容」，GET 搜索页 403 |

因此 config 里把该站点标成 `searchable: 0`。App 端加载与磁力实际投喂**未验证**，需你在 TVBox 实测。

## 转换中修掉的两个坑

1. `_block()` 用 `text.find(open_tag)` 定位 → 页面里 18 个 `<li class="post box ...">` 开标签字符串完全相同，
   全部定位到第一个，导致列表重复 18 条。改成 `_open_tags()` 直接返回 `(开标签, 起始位置)`。
2. 磁力集名一开始是乱码：`%XX` 逐字节 `chr()` 解码成了 latin-1。改成先还原字节再按 UTF-8 解码，
   与 Java `URLDecoder.decode` 一致。


---

# 追加：批量转换记录（12 个爬虫）

这一批把 `jar/XYQ.jar` 里剩下的类一次性转完，共交付 **12 个 Python 爬虫** + 1 份合并配置
`outputs/batch_config.json`（12 个 site，`api` 指向同目录对应文件）。

## 清单

| 爬虫 | 文件 | 类型 | 说明 |
| --- | --- | --- | --- |
| XYQHiker | xyqhiker_spider.py | 规则引擎 | 见前一份记录 |
| 新6V | new6v_spider.py | 单站 | 见前一份记录 |
| UP云搜 | upyunso_spider.py | 网盘搜索 | Base64 响应 → result.items |
| 易搜 | yisou_spider.py | 网盘搜索 | AES/CBC 解分享地址（自带纯 Python AES） |
| 小纸条 Gitcafe | gitcafe_spider.py | 网盘搜索 | 先取 token 再搜 |
| 找资源 Zhaozy | zhaozy_spider.py | 网盘搜索 | 列表页解析；登录取 Cookie 未转写 |
| MP4电影 | mp4mov_spider.py | 单站 | 搜索签名 AES/ECB（时间戳） |
| 哔哩 B站 | bili_spider.py | API 站 | 搜索/详情/播放全走官方 Web API |
| 迅雷电影天堂 | xunlei8_spider.py | 单站 | 内置 tv/list 两套筛选 |
| SeedHub | seedhub_spider.py | 单站 | Bing 站内搜 + ul.seeds 展开 |
| AppYsV2 | appysv2_spider.py | appys API | 多 API 形态分支 + 解析接口探测 |
| AppYs | appys_spider.py | appys API + 解析 | 在 V2 基础上多一整套播放地址→解析接口适配 |

## 公共前导

每个文件都自带一份公共片段（CatVodSpider 不允许本地 import）：`_text/_attr/_select/_block`
极简选择器、`NetSpider` 薄封装（先查 `error` 再查 `code`）、以及 Yisou/Mp4Mov 需要的
**纯 Python AES**（Cha quopy 不带 cryptography，故自带实现，已用 NIST 向量自检：
AES-128/256 ECB 加解密、CBC 首块全部通过）。

## 主机验证结果

| 爬虫 | 结果 |
| --- | --- |
| MP4电影 | ✅ homeContent 11 个分类正确；分类/搜索页所在网络不可达（Network unreachable） |
| 迅雷电影天堂 | ✅ homeContent 分类 + 内置筛选完整；站点 Connection refused |
| SeedHub | ✅ homeContent 3 个分类（含 type_flag=2）；站点不可达 |
| 哔哩 B站 | ⚠️ 接口返回 412（B 站风控），已补「先访问主站取 Cookie」的预热逻辑，需 App 端实测 |
| 找资源 Zhaozy | ⚠️ 请求成功但返回空列表（站点搜索页结构或需登录） |
| 易搜 / UP云搜 / Gitcafe | ⚠️ 沙箱出口被拒（403 / DNS 不可解析），未验证 |
| AppYs / AppYsV2 | 未做主机验证（需要具体 appys API 根，ext 为空时无站可测） |

**App 端加载、缓存、实际起播均未验证**，需你在 TVBox 里导入 `batch_config.json` 实测。

## 已知限制

- 网盘四件套（UP云搜/易搜/Gitcafe/Zhaozy）的 `detailContent`/`playerContent` 在 Java 里委托给
  `PushAgent`（171 KB 的网盘转存播放类），本次未转写，故回 `msg` 说明原因，不假造成功。
- Zhaozy 的 `/login.html` 自动登录（passwoxx 字段 + SharedPreferences）未转写，只用 `searchurl` 直接搜。
- SeedHub 的搜索在 Java 里是 4 线程并发抓详情页，Python 版改串行（避免 App 端线程开销），页数多时会慢。
- AppYs/AppYsV2 的解析接口适配（百度跳转包装、duoduozy/suoyo/iopenyun/wkfile 专用头）按反编译常量逐条还原，
  但这些第三方解析站时效性极强，失效属正常。
- Kuaikan 未转换：它走 `ctlook.facaishiyi.com` 的 RSA + AES/CBC + MD5 签名协议，
  实测该域名接口已 404、HTTPS 握手异常，站点疑似已停；纯 Python 实现 RSA（含 PKCS8 私钥签名）
  成本高且无法验证，故先搁置，需要你确认是否还要硬转。


---

# 追加：第三批转换（JianPian / Ikanbot / Bdys）

来源仍是 `jar/XYQ.jar`（已反编译，零成本）。三个类反编译均完整（0 个失败方法），
 except Bdys 的 detail/player 因 jadx 下载中断未能逐行核对（见下）。

| 爬虫 | 文件 | 说明 |
| --- | --- | --- |
| 简篇 JianPian | jianpian_spider.py | api2.rinhome.com JSON API；请求头带 JPAUTH；分类/首页推荐/搜索/详情全 JSON；线路「边下边播超清版」(tvbox-xg:) 与「在线点播普清版」 |
| Ikanbot | ikanbot_spider.py | v.ikanbot.com；榜单/片单/搜索 HTML + `/api/getResN` 播放接口；内置 4 组筛选 JSON |
| 哔嘀影视 Bdys | bdys_spider.py | yjys.me HTML 模板站；分类 URL 模板带 {s}/{area}/{year}/{order} 占位与 4 轮清理 |

## 验证

- 三个文件均 load OK、`page()` 可用（基类导入已补齐）。
- 主机网络对这三家站点不可达/被拒，未做真实请求验证；App 端未验证。

## 已知限制（重要）

- **Bdys 的 detailContent / playerContent 是按解出的常量与选择器还原的**，没有逐行核对反编译代码
  （jadx 安装包下载多次中断，沙箱网络拉不动 116MB）。categoryContent / homeContent / 列表选择器
  来自反编译代码与常量，可信度较高；detail/player 若字段对不上，请以 App 实测为准再调。
- JianPian 的 `JPAUTH` 与 `code=unknown66e77c26fa3b1b31` 是硬编码常量，站点若换 key 即失效。
- Ikanbot 的 getResN 需要详情页的三个隐藏输入（current_id/mtype/e_token），页面结构变化即失效。


---

# 追加：第四批转换（SP360 / Yj1211 / Ddys）+ Czsapp 受阻说明

来源仍是 `jar/XYQ.jar`。本批用 `jadx --show-bad-code` 二次反编译补齐了普通反编译缺失的方法
（Yj1211/Czsapp/Ddys 的 detail/player 等），确认 still_skipped=0。

| 爬虫 | 文件 | 站点 | 状态 |
| --- | --- | --- | --- |
| 360影视 SP360 | sp360_spider.py | 360kan 纯 JSON API | ✅ 已真实 API 验证（home/category/detail/search 均返回有效数据） |
| YJ1211 直播 | yj1211_spider.py | live.yj1211.work 直播聚合 | ⚠️ 语法/加载通过；站点沙箱 DNS 可解析但请求 Errno -2，需 App 实测 |
| 低端影视 Ddys | ddys_spider.py | ddys.pro WordPress VOD | ⚠️ 语法/加载通过；站点沙箱 DNS 失败，需 App 实测 |

## 各爬虫要点

- **SP360**：`api.web.360kan.com` 的 filter/list、rank、detail、search 四个 JSON 端点。搜索响应已从
  jar 期望的 `data.longData.rows` 变为 `data.video.dy` 列表，已加兼容（先查 longData.rows 再查 video.dy，
  从 url 用 `/m/([^/]+?)\.html` 提取字符串详情 id）。筛选 JSON 来自实测，内嵌于文件。
- **Yj1211**：直播聚合（推荐/斗鱼/哔哩哔哩/虎牙/网易CC/抖音）。`getRecommend{tid}page=` 按平台、
  `getRecommendByAreaAll` 按区域、`getRoomInfo`/`getRealUrl` 取流。质量 code（OD/FHD/SQ/HD/2K/4K…）
  →中文名映射已还原；无流时 `NoStream$nolink`。playerContent 走 m187 header + parse=1。
- **Ddys**：WordPress 结构。分类导航 `li.menu-item a`（f64 提 slug）、列表 `div.post-box-container`、
  详情 `h1.post-title`+`div.abstract`（含 类型/年份/地区/演员/导演/简介 正则标记）、播放
  `.wp-playlist-script` 的 tracks JSON（caption/src1/src3/srctype/subsrc）。播放解析
  `getvddr2/video?id=<src1>&type=mix` → JSON.url；备用源 `v.ddys.pro<src3>`；字幕 `subddr/<subsrc>`。
  首页 set-cookie 缓存供后续请求（反爬）。vod_id 用影片页完整 URL。

## Czsapp（厂长资源 czspp.net）—— 受阻，未转换

Czsapp 的反爬无法在纯 Python（Chaquopy）环境可靠还原，故**未交付爬虫文件**，如实标记跳过：

1. **dncry JS 混淆**：页面返回一段 CryptoJS 混淆 JS（`function dncry ... md5.enc.Utf8.parse(...)`），
   正文需用它解密。Chaquopy 没有 JavaScript 引擎，无法执行 dncry；纯 Python 重写该混淆 CryptoJS
   逻辑需要拿到完整函数体与密钥，而站点沙箱不可达、无法取样，故不可行。
2. **AES/CBC/NoPadding**：另有 AES 解密步骤（纯 Python AES 可实现，tmp/aes.py 已具备），但密钥/IV
   取自 dncry 流程，仍卡在 JS 引擎这一环。
3. **验证页 + Cookie token**：`验证</title>` 验证页与 `c.get("/a20be899...&value=")` cookie token
   进一步增加还原难度。

结论：Czsapp 需 App 端带 JS 引擎的环境或人工逆向 dncry 后才可能转换，本轮搁置。

## 验证

- SP360：主机真实请求验证通过（category total=36352、detail 字段齐全、search 返回《疯狂美人计》等）。
- Yj1211 / Ddys：仅静态核对 + 加载检查（`page()` 可用、分类名正确）；站点沙箱不可达，未做真实请求。
- batch_config.json 已追加 csp_SP360PY / csp_YJ1211PY / csp_DdysPY 三条（共 23 站）。

## 已知限制

- Yj1211 的区域筛选（areaType/area）与 playerContent 的 m187 header 需 App 实测校准。
- Ddys 的 tracks src1/src3/srctype 取舍与 getvddr2/v.ddys.pro 优先级按反编译还原，若播放异常以 App 实测为准。
- Czsapp 未转换（见上）。


---

# 追加：第五批（custom_spider.jar → Dm84 动漫）

来源切换为 `jar/custom_spider.jar`（266 KB，310 个类，已反编译到 tmp/out_custom）。
该 jar 的字符串为**明文**（无 JZU 混淆），并自带 `merge/*` 选择器/JSON 构建库。

| 爬虫 | 文件 | 站点 | 状态 |
| --- | --- | --- | --- |
| Dm84 动漫 | dm84_spider.py | dm84.tv | ⚠️ 静态核对 + 加载通过；站点沙箱连接被重置（Connection reset），需 App 实测 |

## Dm84 要点

- 站点 dm84.tv（动漫站）。导航 `ul.nav_row > li > a`（/list 开头），分类页 `/list-{tid}.html` 取
  `ul.list_filter > li > div` 三组筛选（类型/时间/排序，排序项文字「按时间/按人气/按评分」→ 值 time/hits/score）。
- 分类：`/show-{tid}--{by}-{type}--{year}-{page}.html`；列表 `div.item`（a.title、a.cover@data-bg、span.desc）。
- 详情：`/v/{id}`，`h1.v_title`、`p.v_desc>span.desc` + `og:image`/`og:video:area|class|actor|release_date|director`/
  `og:description` 等 meta。
- 播放：`ul.tab_control > li`（线路名）与 `ul.play_list`（各线路 a 列表）；播放时 GET BASE+href 取 `iframe@src`（parse=1）。
- 搜索：`/s----------.html?wd={key}`。

## 验证

- 语法/加载通过（`page()` 可用，_vid 解析测试通过）。
- 真实请求 dm84.tv 被连接重置（沙箱网络受限），未完成在线验证；需 App 实测。

## 已知限制

- Dm84 的 detail meta 字段名与播放 iframe 依赖站点实际结构，若站点改版需按 App 响应微调。
- custom_spider.jar 内还有约 20 个其它爬虫类（PanSearch/PanSou/Kugou/Kanqiu/JustLive/Hanime/Xb6v/Star 等），
  可在后续批次继续转换。


---

# 追加：第五批续 2（custom_spider.jar → 11 个新爬虫）

在原有 Kugou/Kanqiu/Doll/FirstAid 之后，本轮继续把 custom_spider.jar 中结构可纯 Python 还原的类转写完成。

| 爬虫 | 文件 | 站点 | 主要结构 | 验证 |
| --- | --- | --- | --- | --- |
| Hanime | hanime_spider.py | hanime1.me | 导航 `a.nav-item`（排除 新番預告/H漫畫）；分类 `/search?genre=&page=&sort=&year=`；列表 `div.col-xs-6`（img 第 2 张取 src、`a.overlay@href`、`div.card-mobile-title`），回退 `a` 中含 watch 的链接；详情 `script[type=application/ld+json]`（name/description/thumbnailUrl/contentUrl）；播放 parse=0；搜索 `/search?query=` | 加载/结构通过；站点沙箱不可达 |
| Jable | jable_spider.py | jable.tv | 分类 `div.img-box > a`；列表 `div.video-img-box`（`a@href` 取第 4 段、`div.detail > h6`、`img@data-src`，跳过 .gif）；分类 `?mode=async&function=get_block&block_id=list_videos_common_videos_list&sort_by=post_date&from=NN`；详情 og:title/og:image、`span.inactive-color` 去「上市於 」、从脚本 `var` 片段取 `hlsUrl`；播放 parse=0；搜索 `/search/{key}/` | 加载/结构通过；站点沙箱不可达 |
| JavDb | javdb_spider.py | javdb523.com（init 可换域名） | 固定 4 类（全部/有码/无码/欧美）；列表 `.item`（`a@href/@title`、`img@src`）；分类 `/{tid}?page=N`；详情 `.item.columns div a` 为线路、`.panel-block` 读 類別/片商/日期/時長，出现「歡迎登入」返回 `msg`；搜索 `/search?q=&f=all`；播放 parse=0 | 加载/结构通过；站点沙箱不可达 |
| MissAV | miss_spider.py | missav.com | 首页 `a.block.px-4...` 取 dm/VR 分类 + 每类 filters（filters=individual/chinese-subtitle）；列表 `div.thumbnail`；分类 `/{tid}?[filters=]&page=`；详情 og:title/og:image，播放值用相对 id；播放 parse=1（BASE+id）；搜索 `/search/{key}?page=` | 加载/结构通过；站点沙箱不可达 |
| 18AV | eighteen_spider.py | mjv002.com/zh | 菜单 `ul.animenu__nav > li > a`（仅 random/all/，遇 18H 停止）；列表 `div.post`（a@href、h3、`a > img@src`、div.meta）；分类 `random→list`、`index→page`；详情 `div.video-wrap` 内 h1 与封面；播放 parse=1；搜索 POST `/e/search` 风格表单 `searchform_search/all/{pg}.html`；`isVideoFormat` 排除 afcdn.net，`manualVideoCheck=True`；惰性请求年龄确认页 | 加载/结构通过；站点沙箱不可达 |
| PTT | ptt_spider.py | ptt.red | 导航 `li > a.px-2.px-sm-3.py-2.nav-link`；分类 `/p/{tid}[/c/{c}]?area_id=&year=&sort=&page=`；列表 `div.card > div.embed-responsive`（id 去 `/v/` 前缀）；详情 `/ {id}/1` 的 `ul#w1 > li > a`（线路）与 `div > a.seq.border`（集）；播放 GET 播放页正则 `contentUrl":"..."`；搜索 `/q/{key}?page=` | 加载/结构通过；站点沙箱不可达 |
| 豆瓣 Douban | douban_spider.py | frodo/api.douban.com | 7 个分类（hot_gaia/tv_hot/show_hot/movie/tv/rank_list_movie/rank_list_tv），标题与接口按 jar 映射；条目 vod_id `msearch:{id}`，封面附 `@Referer/@User-Agent`，备注「评分：x」；**原 jar 无 detail/player/search**，本实现按原样以 `msg`/异常声明 | 加载/结构通过；需 App 实测 |
| Star | star_spider.py | histar.tv | 4 类（电影/电视剧/动漫/综艺）；filters 取 `#__NEXT_DATA__.props.pageProps.filterCondition`（label/country/time≥2010）；列表取首页 `cards`（跳过「电视直播」）；分类 POST `aws.ulivetv.net/v3/web/api/filter`（chName/country/label/startTime=endTime/pageSize=16/page）；详情 `collectionInfo`（videosGroup/actor/director/country/desc/name/picurl/time/countStr）；人物用 `[a=cr:{...}]` 链接；搜索 `_next/data/{buildId}/search.json?word=` | 加载/结构通过；站点沙箱不可达 |
| Ysj | ysj_spider.py | dmmiku.com | 首页 `div#hl02..hl06` 取分类与 地區/年份/語言/字母 筛选；列表 `li.vodlist_item`；分类 `/index.php/vod/show[/area/][/class/]/id/20[/lang/][/letter/][/year/][/page/].html`；详情 h2.title、`li.data` 三项 + 主演/导演、`div.content_desc > span`、`div.play_source_tab > a` 与 `ul.content_playlist`；播放 parse=1；搜索 `/index.php/vod/search.html?wd=`（无结果提示判空） | 加载/结构通过；站点沙箱不可达 |
| JustLive 直播 | justlive_spider.py | live.yj1211.work（init 可换） | 5 类并内嵌 jar 的完整 filters JSON（89 个二级分区）；首页 `/api/live/getRecommend`；分类 `/api/live/getRecommendByAreaAll?areaType=&area=&page=`；详情 `/api/live/getRoomInfo` + `/api/live/getRealUrlMultiSource`（`线路*` 键自然排序、qualityName$playUrl）；平台名中文化；搜索 `/api/live/search?...&uid=` | 加载/结构通过；站点沙箱不可达 |
| Xb6v | xb6v_spider.py | xb6v.com | jar 的 `homeContent` 只有字节码，按字节码还原：`#menus` 顶层 li 取菜单，跳过前 2 项与最后 1 项，「电视剧」带 cateId 子筛选；列表 `#post_container .post_hover`（`[class=zoom]`、img、`[rel=category tag]`）；分类 `{tid}{cateId}[index_N.html]`，页码由 `.pagination > a` 末项 `index_(\d+).html` 推出，total 按 jar 规则；详情 `#post_content` 的 magnet 链接分线路、`.context` 用 jar 的正则抽 类别/年代/产地/上映日期/主演/导演/简介；搜索 POST `/e/search/index.php`（show=title&tempid=1&tbname=article&mid=1&dopost=search&keyboard=），并从重定向结果取 searchid 供翻页 | 加载/结构通过；站点沙箱不可达 |

## 本轮公共前导（所有 39 个爬虫文件已同步升级）

修掉了 `_select` 前导里的三处硬伤（之前会影响所有含纯类/多类选择器的爬虫）：

1. `_open_tags` 缺省标签原为 `[a-zA-Z]`，导致 `.item`、`.panel-block` 这类**纯类选择器只匹配单字母标签**（如 `<a class="item">` 能中、`<div class="item">` 永远不中）。现改为 `[a-zA-Z][a-zA-Z0-9]*`。
2. 选择器 token 原来只支持**单个 `.class`**，`span.badge.badge-success`、`.btn.btn-primary`、`.row.d-none` 会整条失效。现支持多 class 同时具备、`[attr]`/`[attr=val]`/`[attr^=val]`，并支持 `#id`。
3. `_select` 原来直接按空白/`>` 切分，`[rel=category tag]` 这类**属性值内含空格**的选择器会被切断。新增 `_sel_tokens` 做括号感知切分。

回归验证：Kanqiu（`.btn.btn-primary`/`.row.d-none`）、Miss（`a.block.px-4...`）、JavDb（`.item`/`.panel-block`）、Xb6v（`[rel=category tag]`）修复前后表现对比确认。

## 验证

- 11 个新爬虫 + 原有 28 个：全部 `py_compile` 通过、`importlib` 加载通过、`Spider` 类存在（共 39 个文件）。
- 新爬虫均用 FakeNet 离线跑通 home/category/detail/player/search 分支，并核对请求 URL 与 POST 体。
- 真实网络：hanime1.me / jable.tv 在沙箱均 `[Errno 101] Network unreachable`（DNS 可解析），未完成在线验证 → 全部标注需 App 实测。
- batch_config.json 追加 11 条：csp_HanimePY / csp_JablePY / csp_JavDbPY / csp_MissPY / csp_EighteenPY / csp_PTTPY / csp_DoubanPY / csp_StarPY / csp_YsjPY / csp_JustLivePY / csp_Xb6vPY（共 **39 站**）。

## 已知限制

- Douban 原 jar 只做列表（无详情/播放/搜索），本实现保持原样：点进详情会得到明确错误提示。
- Xb6v 的 searchid 依赖响应里的最终 URL；若 App 的 `net.req` 不回传 `url`/`headers.location`，则回退在 HTML 内匹配 `searchid=`，仍取不到时只能翻页第 1 页并抛错说明。
- Star 的 filters 只在 `filter=True` 时抓 4 个分类页（jar 每次都抓），减少无谓请求。
- JustLive 线路排序按「自然序」还原（线路2 在 线路10 之前）。
- 所有 porn/直播类站点在沙箱不可达，选择器与字段映射均为按 jar 反编译还原，需 App 实测校准。

## custom_spider.jar 剩余未转（评估后搁置）

| 类 | 原因 |
| --- | --- |
| Ali / PanSearch / PanSou / UpYun / XiaoZhiTiao / YiSo / Zhaozy / Wogg | 依赖 `Ali` 阿里云盘客户端（OAuth token、分享转存、Local 代理、`a(Matcher,String)` 方法未反编译出代码），纯 Python 无法可靠还原 |
| Market | 依赖 Android 剪贴板 / ProgressDialog / 下载到公共目录，非爬虫逻辑 |
| WebDAV / AList | 需用户自有服务器与 ext 配置，且 AList 依赖额外辅助类 |
| Local / Proxy / Push / Notice / Init / JSDemo / XPath* | 基础类或 App 内部组件，非独立站点爬虫 |
| AppYsV2 / Bili / Jianpian / YiSo / Zhaozy | 与已交付同名爬虫重复，无需重转 |


---

# 追加：第六批（spider.jar → 7 个新爬虫）

本轮转向仓库里其余 jar：`spider.jar`(1.77MB)、`pg_spider.jar`(2.97MB)、`pg23_spider.jar`(2.50MB)、`XBPQ_upgraded.jar`(659KB)。
均通过 GitHub git-blobs API（带 UA）取 base64 并落盘 `tmp/*.jar`，再用 jadx 反编译（`--no-res --show-bad-code`）。

| 爬虫 | 文件 | 站点 | 主要结构 | 验证 |
| --- | --- | --- | --- | --- |
| 贝乐虎儿歌 | beilehu_spider.py | vd.ubestkid.com | 固定 6 类（56 儿歌/63 故事/62 少儿/61 古诗/64 认知/65 习惯）；POST JSON `{age,appver,egvip_status,svip_status,vps,subcateId,p}` → `result.items`；条目 id 为 `url@@title@@pic`，时长取 `endInterval/10` 换算 mm:ss（缺省用 brand）；详情按 `@@` 拆；播放 `parse=0`；无搜索（原 jar 返回空） | 离线结构验证通过 |
| 蜻蜓FM | qingtingfm_spider.py | qtfm.cn | 固定 44 类（省市+类型）；GraphQL POST `webbff.qtfm.cn/www`，`radioPage(cid,page)` 取 `contents.items`；详情 `webapi.qtfm.cn/api/pc/radio/{id}` 的 `album`；播放 `lhttp-hw.qtfm.cn/live/{id}/64k.mp3`（parse=0）；搜索 `searchResultsPage` | 离线结构验证通过 |
| 1905电影网 | web1905_spider.py | 1905.com | 固定 6 类；分类 `m/api/loadpage/vodlist/?o=3&catid=&order=3&page=`；详情 `api/content/?m=Vod&a=getVodSidebar`（title/thumb/commendreason/description/direct/starring + `info.series_data` 分集）；播放走 `profile.m1905.com/mvod/getVideoinfo.php`，**签名 = SHA1("cid=..&expiretime=..&nonce=..&page=..&playerid=..&type=hls&uuid=...dde3d61a0411511d")**，按 uhd→hd→sd 取 host+sign+path；搜索 `search/index-p-type-all-q-{key}.html` | 离线结构验证通过（搜索已去重） |
| 养生堂 | yst_spider.py | btime.com | 固定 9 个年份列表（`btv_08da67cea600bf3c78973427bfaba12d_s0_{年}`）；分类 `pc.api.btime.com/btimeweb/infoFlow?list_id=&refresh=1&count=2000&expands=pageinfo`；详情 `app.api.btime.com/video/play?id=` 取 `video_stream[0].stream_url`，线路名「养生堂」；播放 `parse=0` | 离线结构验证通过 |
| DJ呦呦网 | djuu_spider.py | m.djuu.com | 首页只 1 个「曲库」目录（`djlist`）；曲库页 `div.my-3 div.mb-2` 用 `onclick` 里 `('...1_1.html')` 取榜单并把 `1_1.html` 换成 `1_{pg}.html`；榜单页 `div#djuu-musiclist-djlist div.djuu-list-item`（`data-bs-id` + `div.me-2 > span`）；封面带 `@Headers=` 头串；播放 POST `m.djuu.com/play/music`（id）取 `data.url`；搜索 `m.djuu.com/search?musicname=` | 离线结构验证通过 |
| 微短剧 | shortweiguan_spider.py | api.drama.9ddm.com | init 拼 `clientInfo`（随机串 md5，jar 取 Build.MODEL/BRAND）；分类 `shortVideoTags` 取标签；列表 POST `drama/home/search`（audience/order/page/pageSize/searchWord/subject）；详情 `shortVideoDetail` 每集 `videoClarityList` 的 JSON 做 base64 作为播放值；播放时解码 base64 返回 `[name,url,...]` 数组（parse=0）；搜索同一 search 接口 | 离线结构验证通过 |
| 博看听书 | tingbokan_spider.py | api.bookan.com.cn | 前 11 类（1303..1313）；分类 `voice/book/list?instance_id=25304&page=&category_id=&num=24`，`data.last_page` 作 pagecount；详情循环 `voice/album/units?album_id=&page=&num=200&order=1` 直到 last_page，集名 `title$file`，备注「更新于 updated_at」；播放 `parse=0`；搜索 `es.bookan.com.cn/api/v3/voice/book` | 离线结构验证通过 |

## 本轮 jar 盘点（重要结论）

1. **XBPQ_upgraded.jar**：只含 `Init`、`XBPQParser` 和 merge 库。`XBPQParser` 是**基于 Android WebView / X5 内核的嗅探式播放解析器**（`shouldInterceptRequest` 抓 m3u8、`Init.run` 挂 WebView、`QbSdk` 腾讯 X5），不是纯 HTTP 爬虫 → **不可转 Python**。`spider.jar` 里的 `XBPQ` 是同作者的规则引擎（1.28MB，`homeContent/categoryContent/decrypt/getToken` 等，使用自定义加密与规则协议），体量远超单轮预算，暂搁置。
2. **spider.jar**：175 个 spider 类（含内部类），已完整反编译到 `tmp/out_spider`（121 个 Java 文件）。多数类与已交付爬虫重复或依赖网盘/本地服务：
   - `ALLLive` 依赖本机 `127.0.0.1:5266` 服务与 `/iptv_auth_token` 文件 → 不可转。
   - `Sports88` 与已交付 `kanqiu_spider.py`（88kanqiu.tw）同源变体（域名 88kanqiu.la、`play→source`、parse=1）→ 未重复转。
   - `Baiku/KuLe/GuiGui/QuPanSo/Pan*` 均继承 `Pan`（网盘转存/分享解析基类），同 Ali 系列 → 搁置。
   - `Hxq`(122KB)、`AppYsV2`(58KB)、`Bili`(53KB)、`QiShui`(47KB)、`Gulu`(44KB)、`AnimeGHG`(39KB)、`Duboku`(35KB)、`Config`(33KB)、`AppV7`(30KB) 等大体量类待后续批次。
3. **pg_spider.jar / pg23_spider.jar**：272 / 284 个 spider 类，**网盘类占大半**（Quark/UC/AliShare/P115/PikPak/Thunder/TG云盘/Samba…），且与 custom_spider/spider.jar 大量重名。`pg23_spider.jar` 已完整反编译到 `tmp/out_pg23_spider`（146 个 Java 文件），其中新站候选：AvTime、Bdys01、Bt0/BtSearch/BtSow、Cable、Clg、DaPanSo、Duanju、EightEight、FourKHDR、Funletu、Gaoqing、Gxqvlj、Hdhive、HuaDu、HunHePan、Iktv、Iqiyi、JavBus、Jiohub、Libvio、LvDou、Maolv、Mayiys、MiaoSou、MmYs、Moli、NanGua、Netflav、NiNi、Olevod、Panta、Panyq、PikaSo、Ppxzy、Qianfan、SeHuaTang、TTian、TZFile、Taohuazu、Top888、Wo4k、Wobg 等。`pg_spider.jar` 因单次反编译超时未跑完（与 pg23 高度重合，可按需再补）。

## 验证

- 7 个新爬虫 `py_compile` 通过、`importlib` 加载通过；全部用 FakeNet 跑通 home/category/detail/player/search（含 403/error 分支）。
- 沙箱无外网（`Errno 101 Network unreachable`），本轮所有站点均未在线验证 → 需 App 实测。
- `batch_config.json` 追加 7 条：csp_BeiLeHuPY / csp_QingtingFMPY / csp_Web1905PY / csp_YSTPY / csp_DjuuPY / csp_ShortWeiguanPY / csp_TingBokanPY（共 **46 站**）。

## 已知限制

- 1905 播放签名含 `nonce/expiretime`（600 秒有效）与随机 `uuid`，每次播放都要重新请求；`playerid` 由 uuid 去横线后第 5~20 位截取，按 jar 还原。
- 微短剧的 `clientInfo` 在 App 里用真实机型的 `Build.MODEL/BRAND` + 随机串 md5，这里固定为 Android/空品牌 + 随机 md5；若服务端校验机型，需在 App 侧替换。
- Djuu 榜单目录用到网页 `onclick` 内嵌路径，已用引号配对的专用解析；若站点改模板需调整。
- Web1905 搜索页结构用极简选择器近似 `nth-child`，做了按 vod_id 去重；若站点改版需微调。
- 蜻蜓FM 分类页每页 12 条，`pagecount` 按“满 12 条则 +1”推断（jar 也是这个规则）。


## 第六批真实网络验证结果（沙箱可出网时补测）

| 爬虫 | 首页 | 分类 | 详情 | 播放 | 搜索 | 备注 |
| --- | --- | --- | --- | --- | --- | --- |
| BeiLeHu | ✅ 20 条 | ✅ 38 条 | ✅ | ✅ UA 直链 mp4 | — | jar 首页用 subcateId=1 实测返回 `errorCode -100002`（列表空），本实现改用首个分类 56（儿歌）取首页推荐 |
| QingtingFM | ✅ 44 类 | ✅ 12 条/页 | ✅ 含 album 标题封面简介 | ✅ `64k.mp3` 返回 200 audio/mpeg（32k 可播，128k 404） | ✅ 15 条 | 直播流为长连接，GET 会持续读取（r.request 超时属正常） |
| Web1905 | ✅ 6 类 | ✅ 30 条（评分写入备注） | ✅ title/starring/direct/description | ⚠️ 签名接口返回 `StatusCode 407 该URL已经失效` | ✅ 命中 | 详见下方限制 |
| YST（养生堂） | ✅ 9 个年份 | ✅ 367 条 | ✅ 取到 `video_stream[0].stream_url`（mp4） | ✅ 直链 | — | 详情接口本身无 title 字段，名称留空（与 jar 一致） |
| Djuu | ✅ 曲库目录 11 项 | ✅ 30 条/页 | ✅ | ✅ `mp4.djuu.com/...m4a?t=&sign=` | ✅ 30 条 | 目录 `onclick` 为 `djuuSwitch.djlist('/djlist/115_0_1_1.html')`，已用引号配对解析并替换 `1_1.html`→`1_{pg}.html` |
| ShortWeiguan（微短剧） | ✅ 32 个标签 | ✅ 30 条/页 | ✅ 42 集 | ✅ 解出 1080P/720P 多条 mp4 | ✅ 30 条 | 详情 API 同时返回 1080P/720P，播放返回 `[name,url,...]` 数组 |
| TingBokan（博看听书） | ✅ 11 类 | ✅ 24 条/页（pagecount=last_page 23） | ✅ 60 集，备注「更新于 …」 | ✅ `audio.bookan.com.cn/...m4a` | ✅ 20 条 | — |

### 1905 播放的现状与限制

- 已按 jar 逐字还原签名：`sign = SHA1("cid=…&expiretime=now+600&nonce=now&page=<编码后的播放页URL>&playerid=<uuid去横线第5~20位>&type=hls&uuid=<uuid>.dde3d61a0411511d")`，
  再请求 `https://profile.m1905.com/mvod/getVideoinfo.php?…&signature=…&callback=`。
- 实测多个影片（含 2013 老片与 2024 新片）、带会话 cookie、`page` 编码/未编码两种写法，接口**一律返回 `StatusCode 407 该URL已经失效`**，
  说明该接口已在服务端加了新校验或已下线（jar 里也没有别的取流路径；详情接口 `api/content` 不含可播地址）。
- 因此 **Web1905 的播放暂不可用**，首页/分类/详情/搜索正常；若后续要修，需要在 App 侧抓包看现在的取流请求。


---

# 追加：第七批（pg23_spider.jar 新站 → Zuise / Moli）

pg23_spider.jar 的字符串是 **XOR 加密**：`com.github.catvod.parser.merge.L0.a.b(byte[] cipher, byte[] key)`
（逐字节异或、密钥循环）。已用 Python 还原解码器（`tmp/pg23_decode*.py`），把 145 个类的密文字符串批量解成明文
（`tmp/pg23_dec11b/`），据此挑出结构可纯 Python 还原且**当前仍可访问**的站点。

| 爬虫 | 文件 | 站点 | 主要结构 | 真实网络验证 |
| --- | --- | --- | --- | --- |
| 最色 Zuise | zuise_spider.py | zuise.co | 首页 `ul>li>a[href~=/list/]` 取分类（10 个）；列表 `div.ff-vodlist__box`（`a@title` + `img@data-original` + `span.pic-text`）；分类 `/list/19-read-id-19-p-<page>`；详情从 `cms_player = {...}` 取 `url`；播放直链 parse=0；搜索 `/index.php?s=vod-search&wd=`（实测该路径才有结果，`vod-so` POST 返回空列表） | ✅ 首页 10 类 + 84 条、分类 30 条、翻页 21 条、详情取到 m3u8、播放直链、搜索 30 条 |
| HDmoli | moli_spider.py | hdmoli.com | 首页 `a[href*=/mlist/index]` 取 3 类（电影/剧集/动画）；列表 `div.myui-vodlist__box`；分类 `/mlist/index<tid>.html`，第 2 页起 `/mlist/index<tid>-<page>.html`；详情 `.myui-content__detail h1` + `p.data`（分类/年份/地区/演员/导演）+ meta description；**站点已改版为网盘资源**（`button.resource-option[data-url]` 的夸克/百度/PikPak），无直链；搜索 `/search.php?searchkey=`（`ul#searchList li`） | ✅ 首页 40 条、分类 20 条 + 第 2 页、详情字段齐全（含 3 个网盘链接）、搜索 10 条 |

## 关键结论

1. **jar 里站点大量已停用/换域**：Duanju（duanju.one）、HuaDu（huaduys.com）、Cable（cableav.tv）、Libvio（libvio.fun）、
   JavBus、Netflav（netflav5.com）、Panta、Ppxzy（ppxzy.ink 现在是 welcome 占位页）、Hdhive、NiNi（api.nivodz.com 不通）、
   Gaoqing、Gxqvlj、Maolv、SeHuaTang、Wo4k、Top888、YingShi、Yinyuetai、Wogg、Xojav（Cloudflare 403）、
   8Eight（662688.xyz）、Mayiys（rzys.cc 返回壳页且 csrf 依赖 RSA 签名）、NanGua（changmengyun.com 返回壳页）、
   Bt0（3bt0.com 是未完成的「影视管理系统」）、4KHDR（4khdr.cn 已变成冰球比分网）、Taohuazu（thza.cc 被反诈页拦截）
   等**全部不可用**，按要求如实跳过，不写猜测性选择器。
2. **Jiohub（jiohub.top）HTTPS 证书异常；www.jiohub.com 返回跳转 /lander 的停靠页** → 站点已死，未转。
3. **Moli 的 jar 逻辑仍按旧版（myui 模板 + `ul.downlist a`），站点现状已改为网盘资源页**；本实现按**站点现状**写：
   播放地址给出 `网盘$链接` 列表（夸克/百度/PikPak），不伪造直链。
4. Zuise 的搜索在 jar 里未体现（该类没有 searchContent 的明文路径线索），实测站点搜索入口为
   `/index.php?s=vod-search&wd=`，已按此实现并验证。

## 验证

- 两个新爬虫 `py_compile` 通过、`importlib` 加载通过；均用**真实网络**跑通 首页/分类/翻页/详情/播放/搜索 全链路。
- `batch_config.json` 追加 2 条：csp_ZuisePY / csp_MoliPY（共 **48 站**，48 个爬虫文件一一对应）。

## 已知限制

- Zuise 详情页 `vod_name` 取 meta description（jar 同款逻辑），显示会偏长；`vod_pic` 为空。
- Moli 无直链播放，`playerContent` 直接返回网盘链接（parse=0），App 里会交给外部打开/解析。
- Moli 演员字段带「展开」按钮文字（站点模板所致），若影响观感可在 App 侧截断。
- 其余 pg23 新站因站点失效未实现；若日后恢复，可按 `tmp/pg23_dec11b/` 里的解码源码继续。


---

# 追加：第八批（spider.jar 大体量类 → Duboku / TingJinxia / DongPian / KanJuAI）

| 爬虫 | 文件 | 站点 | 主要结构 | 真实网络验证 |
| --- | --- | --- | --- | --- |
| 独播库 Duboku | duboku_spider.py | api.dbokutv.com | JSON API + 动态签名 `?sign=&ssid=&token=`：`sign`/`token` 是分别以 `now+60`/`now+38` 为种子的伪随机串（字符集不同），`ssid` = base64(时间戳串与毫秒串交错)；返回里的 DId/TnId/VId/HId 都是「每 10 字符反转 + '.'→'=' + base64」编码，用 `_decode` 解。首页 `/home`、分类 `/vodshow/...`、详情 `/voddetail/<id>`、播放 `/vodplay/<id>` → `HId` 即 m3u8、搜索 `/vodsearch&wd=` | ✅ 首页 9 个板块、分类 24 条、详情 47 集、播放 m3u8、搜索通过（**注意：接口有频率限制，短时间多次请求会返回 HTTP 417，需降频/重试**） |
| 堇夏听书 TingJinxia | tingjinxia_spider.py | m.ting15.com | 固定 9 类；分类页 `/<tid>/`、`/<tid>/index<N>.html`；列表 `section a[href$=.html]:has(h3)`（首页另走 `div.tlist > a`）；详情 `.binfo h1` / `.bimg img` / `.binfo p`（作者/类型/状态/播音）/ `.intro p` / `.plist a.f`；播放先取分集页 `meta[name=_b/_p/_cp/_c]`，再 POST `/?s=api-getneoplay`（**body 必须是 dict 形态**，raw string 会返回 `{"url":null}`），失败回退 `audio#player@src`；搜索 `/?s=ting-search-wd-<key>` | ✅ 首页 4 条、分类 8 条（pagecount 34）、详情 2 集、播放 mp3、搜索通过 |
| 懂片帝 DongPian | dongpian_spider.py | dongpian18.com | 5 个 x-ai-movie-* 签名头：`HMAC-SHA256(key, "METHOD\nPATH\n毫秒时间戳\n随机16字节hex")`；播放前先 POST `/v1/users/anonymous` 拿 `ai_movie_session` cookie；首页 `/v1/feed/home`、分类 `/v1/browse/catalog?kind=`、详情 `/v1/catalog/<id>/detail` + `/episodes`、播放 `/v1/playback/resolve/<token>` → `line_options[].url` 形如 `resolve://<ticket>`，再 POST `/v1/playback/resolve-line` 带 `{"ticket":...}` 取 `line.url`；搜索 `/v1/browse/catalog?&q=` | ✅ 首页 7 类 87 条、分类 24 条（pagecount 9）、详情 32 集、播放 m3u8、搜索 9 条 |
| 看剧AI KanJuAI | kanjuai_spider.py | kanju18.com | 与 DongPian 完全同构，仅域名/显示名/HMAC key 不同（key 为 jar 内另一串） | ✅ 全链路通过（首页 87、分类 24、详情 32 集、播放 m3u8、搜索 9） |

## 本轮踩到的坑（已修）

1. **Duboku 的 Referer**：带 `Referer: https://www.duboku.tv/` 会被 WAF 回 417，只能只带 UA。
2. **Duboku 频率限制**：连续请求会 417（冷却约 1~2 分钟后恢复），App 侧若快速翻页可能遇到，需要重试/放宽间隔。
3. **TingJinxia 的 POST body**：`net.req` 传 raw string 时服务端返回 `{"url":null,"status":1}`；改成传 dict（由宿主按表单编码）后正常拿到地址。若 App 的 net.req 不支持 dict body，需回退到「用 audio#player 的 src 或分集页 URL」。
4. **TingJinxia 的 cookie**：分集页的 `PHPSESSID` 需带到播放 POST；已实现 set-cookie 捕获与回传。

## 已评估但本轮未转（否则风险高/站点不可达）

- `Hxq`(122KB)、`YunDuo`(65KB)、`QiShui`(47KB)、`Gulu`(44KB)、`AnimeGHG`(39KB)、`AppV7`/`App99`/`AppDrama` 等：
  **站点域名已失效或不支持直连**（hxqapi.hiyun.tv 404、api.qishui.com 404、4kyszx.top 连接被重置等），且部分含 RSA/AES 握手，无法在线验证，暂不写猜测实现。
- `ACFun`(14KB)、`BiliYS`(17KB)、`Kuwo`(17KB) 等：站点可访问但 jar 里逻辑量大且依赖平台签名/登录态，留待后续。
- `YGP`(6huo.com)、`Ggu`、`Feiyu`(4kyszx.top) 等：连接被重置或 404，站点不可达。

## 验证与状态

- 4 个新爬虫 `py_compile` + `importlib` 加载通过，均用真实网络跑通 首页/分类/详情/播放/搜索。
- `batch_config.json` 追加 4 条：csp_DubokuPY / csp_TingJinxiaPY / csp_DongPianPY / csp_KanJuAIPY（共 **52 站**）。

## 已知限制

- Duboku 接口对请求频率敏感（417），App 侧建议失败重试一次并降低翻页频率。
- TingJinxia 的播放接口用 dict body；若宿主不支持 dict，会走 `audio#player` 回退（可能为空，再看分集页 URL）。
- DongPian 的 `line_options` 里 url 是 `resolve://` 票据，需要再 POST resolve-line；jar 只取前 6 条线路并跳过「预告/花絮」。
- DongPian/KanJuAI 的签名带毫秒时间戳，客户端时钟偏差过大会被拒。



## 第九批：pg23/spider.jar 存活新站（AV时间 / 看剧Me）

| 爬虫 | Python 文件 | 站点 | 结构摘要 | 验证 |
| --- | --- | --- | --- | --- |
| AV时间 AvTime | avtime_spider.py | avtime.tv | macCMS + wntheme27，服务端渲染；首页 `/`、分类 `/vodshow/{tid}--------{pg}---/`、搜索 `/vodsearch/-------------/?wd=`（分页 `/vodsearch/{kw}----------{pg}---/`）；列表 `a.card`/`a.card-item` > `.card-box`（`img@data-src` 封面、`.desc` 标题、`.read span` 观看数、`.play-time` 时长）；详情与播放同一地址 `/vodplay/{id}-{sid}-{nid}/`，`var player_aaaa = {...}` 的 `url` 即 m3u8 | ✅ 首页 72 条、6 个顶层分类 + 子分类 folder、分类 28 第 1/2 页（pagecount 665）、搜索两页（pagecount 452）、详情 + 播放拿到 m3u8 |
| 看剧Me KanJuMe | kanjume_spider.py | yunqiapi.kanju.me | 纯 JSON API + 双层 AES：请求头 `sign = iv(16hex) + base64(AES-256-CBC(JSON{version,appId,uuid,timestamp}, key, iv))`（key 在 jar 里写死，IV 即 sign 前 16 字符），响应 `{"status":200,"obj":"…"}`，obj 前 16 字符为 IV、其余 base64 密文；接口 `/v1-0/category`、`/v1-0/vods/by-category`、`/v1-0/vods/detail/{id}`、`/v1-0/vods/by-name`、`/v2-0/vods/parse` | ✅ 分类 8 个、by-category 15 条/页（pages 2537 total 38048）、详情 5 条线路 × 34 集、parse 返回 mp4、搜索 7 条 |

### 本轮探测结论（未转）

- **AppTe**（api.bteys.com）：接口可达但 `/api/index/index`、`/api/film/library`、`/api/search/searchvideo` 全部返回 `{"code":0,"msg":"暂无数据"}`，站点数据为空 → 不转。
- **AnimeHuazi**（www.huazidm.com）：接口可达；但详情 `playSources[].episodes[].url` 全为空串，搜索返回 `code:4001 需要验证码`，无法播放 → 不转。
- **XiaoZhang**（xzyshd.com）、**AiPan**（aipan.me）、**Funletu**（v.funletu.com）：都是网盘分享（Quark/Ali/迅雷/夸克）聚合，详情是网盘链接，依赖云盘客户端 OAuth/转存，按既定口径搁置。
- **Wobg/Wogg**（wobge.run.goorm.io）、**Jojo**（jiohub.top）、**Ying**（iyhdmm.com）、**Clg**（clgvip1.xyz）、**BtSow**（btsow.motorcycles）、**MiaoSou**（miaosou.fun）、**YQKan**（txapi1.dbdd1.com）、**Pikaso**（pikaso.top）、**Xinhuanet?/Xpanpan**（xpanpan.site）、**TZFile**（t-rex.tzfile.com 403）：域名不可达或被拒 → 不转。
- **DaPanSo**（dapanso.com）、**YunSo**（yunso.net）、**HunHePan**（api.hunhepan.com）、**YunPanOne**（yunpan1.cc）、**MmYs**（moguys.xyz）：站点可达，但属网盘搜索/论坛，遵循网盘口径搁置。

### 验证与状态

- 2 个新爬虫 `py_compile` + `importlib` 加载通过；AvTime 用真实网络跑通 首页/分类/详情/播放/搜索；KanJuMe 的 4 个接口（category / by-category / detail / parse / by-name）均用宿主通道真实请求并解密校验通过。
- `batch_config.json` 追加 2 条：`csp_AvTimePY` / `csp_KanJuMePY`（共 **54 站**）。

### 已知限制

- AV时间：顶层 6 个分类（chsub/chinese/japan/japanun/oversea/ani）在 `pg>1` 返回空，第一页返回子分类 folder 项（`vod_tag=folder`），由 App 二次进入数字 type id。
- AV时间：站点在 Cloudflare 后面，对缺少 `Accept-Language` 等浏览器头的请求会偶发断连；爬虫已带完整头。
- AV时间：`vod_pic` 用默认图（详情页不含封面），列表页有封面。
- 看剧Me：`sign` 里带毫秒时间戳，客户端时钟偏差过大会被拒；`uuid` 每次 `init` 随机生成（与 jar 行为一致）。
- 看剧Me：`playerContent` 的 id 为 `<code>|<vodId>|<集序号>` 三段格式，缺段会直接返回 msg。



## 第十批：spider.jar 存活新站（梨园荟 / GirigiriLove / 星辰影视）

| 爬虫 | Python 文件 | 站点 | 结构摘要 | 验证 |
| --- | --- | --- | --- | --- |
| 梨园荟·戏曲 AppLY | apply_spider.py | fly.daoran.tv | 全 POST JSON，公共头固定 `md5: SkvyrWqK9QHTdCT12Rhxunjx+WwMTe9y4KwgeASFDhbYabRSPskR0Q==`（jar 写死，非动态签名）；`/API_ROP/page/setinf/get` 取 sects、`/API_ROP/search/album/list` 取列表、`/API_ROP/album/res/list` 取详情、`/API_ROP/play/get/playurl` 取 m3u8；封面 `https://ottphoto.daoran.tv/HD/`+img | ✅ 81 个分类、分类第 1 页 20 条/共 45 页、详情 2 集、播放拿到 m3u8；搜索接口站点未提供（jar 也是 super 空实现） |
| GirigiriLove 动漫 AnimeGiri | animegiri_spider.py | m3u8.girigirilove.com | macCMS 风格 JSON：`/api.php/App2/likeList` 首页、`/api.php/Vod/get_list?type_id=&offset=&limit=`、`/api.php/Vod/get_detail?vod_id=`（返回 vod_play_from/vod_play_url）、`/api.php/Vod/get_list?...&vod_name=` 搜索；封面域名实测需用 `https://jpg.girigirilove.com/`（m3u8 主机同路径 404） | ✅ 首页 10 条、分类 type_id=2 共 159 页/第 1-2 页、搜索 3 条、详情 2 集、播放 m3u8；封面 URL 实测 200 image/webp |
| 星辰影视 XingChen | xingchen_spider.py | www.ixcyy.tv | 服务端渲染 HTML：分类 `/vs/{tid}--------{pg}---.html`（列表 `a.public-list-exp` + `img.gen-movie-img@data-src` + `span.public-list-prb`）、详情 `/d-{id}.html`（`h3.slide-info-title`、`div.detail-pic img@data-src`、`span.slide-info-remarks` 三处、`div#height_limit` 简介、`div.anthology-tab a` + `ul.anthology-list-play li a.this-link`）、播放页 `/p/{id}-{sid}-{nid}.html` 内取 m3u8、搜索 `/s{kw}.html` | ✅ 分类 1265 页/第 1-2 页 56 条、搜索 10 条（含片名）、详情「欢乐节拍」年份/地区/备注齐全、播放拿到 m3u8 |

### 本轮改动与踩坑

- **XingChen 首页已改成静态壳**：jar 里的 `div.slide-time-list div.slide-time-bj` 在现版本首页已不存在（首页 HTML 仅 23 KB，列表由 JS 渲染）。处理办法：先尝试旧选择器，取不到就退化为「电影」分类第 1 页作为首页推荐，`homeContent` 里的 `list` 不会为空。
- **XingChen 搜索页结构与分类页不同**：搜索结果标题不在 `a@title`，而在 `div.thumb-txt`；统一改为「按 `a.public-list-exp` 取窗口，title → thumb-txt → img@alt」三级回退，分类页与搜索页共用同一解析。
- **AnimeGiri 封面域名**：详情接口返回的是相对路径 `upload/vod/...`，拼 `m3u8` 主机会 404，实测必须用 `jpg.girigirilove.com`；已在爬虫里写死该图片域名。
- **AppLY 的 md5 头**：看着像签名，其实是 jar 里写死的常量，服务端不校验动态值，直接照抄即可。

### 验证与状态

- 3 个新爬虫 `py_compile` + `importlib` 加载通过；三者均用真实网络跑通「首页 / 分类 / 详情 / 播放」，AnimeGiri 与 XingChen 另跑通搜索。
- `batch_config.json` 追加 3 条：`csp_AppLYPY` / `csp_AnimeGiriPY` / `csp_XingChenPY`（共 **57 站**）。

### 已知限制

- 梨园荟：无搜索（站点无搜索接口，jar 亦为空实现）；分类数量多（81 个），首屏只渲染分类表。
- 梨园荟：`userId`/`project` 为 jar 内写死的固定值，若服务端收紧鉴权会失效。
- GirigiriLove：详情接口的 `vod_play_url` 直接透传（形如 `01$https://…/playlist.m3u8#02$…`），线路名为 `chs` 等原始值。
- 星辰影视：分类 `pagecount` 取自分页区最大页码，站点总页数很大（1265），App 侧翻页需以 pagecount 为准；详情线路名取 `anthology-tab` 文本并去掉尾部数字，取不到时回落为「线路N」。



## 第十一批：spider.jar 短剧与音乐（七猫短剧 / 酷我音乐）

| 爬虫 | Python 文件 | 站点 | 结构摘要 | 验证 |
| --- | --- | --- | --- | --- |
| 七猫短剧 ShortQimao | shortqimao_spider.py | qmplaylet（api-store / api-read） | 先取域名 `neptune.qmplaylet.com/playlet-domain-android.json`（`data.bc`→store、`data.ks`→read）；设备 JSON → base64 → 字符替换表得到 `qm-params`（`+→P`、`/→X`、数字/大写/小写各用一张替换表）；业务参数按 key 排序拼 `k=v` + 盐 `d3dGiJc651gSQ8w1` 取 md5 作 `sign` 参数；请求头 `sign = md5("AUTHORIZATION=…qm-params=<qm>reg=" + 盐)`；接口 `store /api/v1/playlet/index`、`store /api/v1/playlet/search`、`read /player/api/v1/playlet/info`（`play_list[].video_url` 直接是 m3u8） | ✅ 195 个分类；分类第 1/2 页 14 条（都市情感）；详情《她在星河之洲》80 集、intro 完整；搜索「婚姻」10 条（标题已去 `<font>` 高亮）；播放拿到 `cdn-vod-playlet.wtzw.com/…m3u8` |
| 酷我音乐 Kuwo | kuwo_spider.py | kuwo.cn（歌手维度） | 以歌手为条目：`wapi.kuwo.cn/api/www/artist/artistInfo?category=&pn=&rn=30` 取歌手、`artist?artistid=` 取资料、`artistMusic?artistid=&pn=` 取歌曲（最多 10 页 / 300 首）、`nmobi.kuwo.cn/mobi.s?type=convert_url_with_sign` 取 mp3、`search.kuwo.cn/r.s?ft=artist` 搜歌手 | ✅ 10 个分类；分类第 1 页 30 条 / 共 56 页（首位周杰伦）；详情取得 200 首（7 页后触发 429，已加重试退避）；搜索「周杰伦」30 条；播放拿到 `kw-er.kuwo.cn/…M500000bYDl….mp3` |

### 本轮踩坑

- **ShortQimao 的 `qm-params` 不是标准 Base64**：jar 把标准 Base64 结果按「字符类别」映射到三张替代表（数字/大写/小写各一张），`+`→`P`、`/`→`X`，其余（含 `=`）原样保留。照抄这套映射才能通过服务端校验。
- **ShortQimao 的域名下发没有 `bc` 字段**：现版本只给 `main/acc/uc/ks/sc/…`，`bc`（store）为空，因此回落 jar 里的默认 `https://api-store.qmplaylet.com`；`ks` 正确指向 `api-read`。
- **酷我 wapi 有 429 频率限制**：连续翻 10 页必被打断。已实现「每页最多重试 3 次 + 0.8s 递增退避 + 页间 0.6s 间隔」，实测能稳定取到 200 首；再往上仍可能被限流，故详情里 `vod_remarks` 如实显示实际取到的歌曲数。
- **酷我搜索页标题带高亮**：`search.kuwo.cn` 返回的歌手名里可能含 `<font>` 等标签，已用正则清掉。

### 验证与状态

- 2 个新爬虫 `py_compile` + `importlib` 加载通过；均用真实网络跑通「首页/分类/详情/播放」，ShortQimao 与 Kuwo 另跑通搜索。
- `batch_config.json` 追加 2 条：`csp_ShortQimaoPY` / `csp_KuwoPY`（共 **59 站**）。

### 已知限制

- 七猫短剧：分类用 `next_id` 游标翻页，站点不返回总页数，`pagecount` 采用「有数据就 +1」的策略（与 jar 一致），App 端翻到空页即止；搜索固定只取第 1 页（jar 同）。
- 七猫短剧：`session-id` 用毫秒时间戳、`0` 参数用「AUTHORIZATION + 时间戳」，二者参与签名，客户端时钟偏差过大可能被拒。
- 酷我音乐：条目是「歌手」不是「歌曲」，首次进详情要串行拉最多 10 页，耗时较长；受 429 影响时可能少于 300 首。
- 酷我音乐：`convert_url_with_sign` 对部分版权歌曲会返回空 url，此时播放返回 `msg`（不伪造地址）。



## 第十二批：spider.jar（ACFun / 兔小贝儿歌）

| 爬虫 | Python 文件 | 站点 | 结构摘要 | 验证 |
| --- | --- | --- | --- | --- |
| ACFun | acfun_spider.py | www.acfun.cn | 导航 `GET /rest/pc-direct/page/queryNavigators`；排行 `GET /rest/pc-direct/rank/channel?rankLimit=30&rankPeriod=DAY`；分类 **POST 表单** `/rest/pc-direct/channel/resource/query/match`（`sortField=rankScore`、`channelId`、`page`）→ `feed[]`；详情 `GET /v/ac{id}` 里按大括号配对截取 `window.videoInfo`；播放 **POST 表单** `/rest/pc-direct/play/playInfo/ksPlayJson`（`resourceId`、`resourceType=2`）→ `playInfo.ksPlayJson` → `adaptationSet[0].representation[]` 的 `qualityType`/`backupUrl[]`，按 1080p→720p→540p→360p 取最优 | ✅ 12 个导航（剧场/动画/娱乐/生活…）、首页排行 30 条、分类第 1 页 29 条、详情「ありえない理由で打ち切られた漫画3選」年份/UP 主/分区齐全、播放拿到 720p m3u8 |
| 兔小贝儿歌 TuXiaoBei | tuxiaobei_spider.py | bd.tuxiaobei.com | 大类 `GET /list/mip-data?typeId=&page=&callback=jsonp`（jsonp 包裹的 `data.items[]`）；小类专题 `GET /subject/{id}` 走 HTML 卡片正则（`href="/play/(\d+)"` + `mip-img src` + `class="title"` + `class="time"`）；详情/播放 `GET /play/{video_id}` 取 `<h1>`、`video-src`、`poster`；搜索 `GET /search/index?key=` 复用同一套卡片正则；共 4 大类 + 44 小类（jar 内写死的表） | ✅ 48 个分类、大类「儿歌」第 1/2 页各 30 条、小类「兔小贝原创儿歌」266 条、详情《小闹钟》带 mp4、搜索「小闹钟」1 条、播放 mp4 直链 |

### 本轮踩坑

- **ACFun 的分类与播放接口必须用 POST 表单**：`channel/resource/query/match` 用 GET 一律返回 `{"result":11,"error_msg":"网络错误，请稍后再试"}`，换成 `application/x-www-form-urlencoded` 的 POST 才正常；`playInfo/ksPlayJson` 同理（jar 里的 `C0485b.g` 就是这个语义）。
- **ACFun 的 `window.videoInfo` 要按大括号配对截取**：`description` 里常有花括号和转义引号，简单 regex 会截断；已实现带字符串状态机（跳过 `\"`）的深度计数截取。
- **兔小贝正则转义踩了生成脚本的坑**：模板里写 `\\d` 生成出来变成 `\\d`（转义过头），导致专题页匹配 0 条；改为用原始字符串生成模板后修正为 `\d`，并把文档字符串里的 `\d` 换成占位文字以消除 SyntaxWarning。
- **兔小贝搜索偶发超时**：`/search/index` 响应较慢，已把该请求超时放宽到 25s，并在失败时返回空列表（不伪造成果）。

### 验证与状态

- 2 个新爬虫 `py_compile` + `importlib` 加载通过；均用真实网络跑通「首页/分类/详情/播放」，兔小贝另跑通搜索。
- `batch_config.json` 追加 2 条：`csp_ACFunPY`（searchable=0，jar 亦无搜索）/ `csp_TuXiaoBeiPY`（共 **61 站**）。

### 已知限制

- ACFun：无搜索（jar 的 `searchContent` 直接返回空列表，站点搜索走另一套带签名接口）；分类接口不返回总页数，`pagecount` 用「有数据 +1」策略，翻到空页即止。
- ACFun：只返回单条最优清晰度的 m3u8（jar 是把全部清晰度塞进 `url` 数组），宿主若需要多清晰度切换需改造。
- ACFun：弹幕（jar 通过 proxy 提供 XML）未实现——Python 爬虫没有等价代理出口。
- 兔小贝：小类专题只有第 1 页（站点本身不分页），`page>1` 返回空；大类用 `page` 翻页且站点不返回总页数。



## 第十三批：全量评估（本轮无新增可转站）

**方法**：把 4 个 jar 的反编译树（`out_spider` / `out_custom` / `out_xyq` / pg23 解码明文）里所有未转写的类做穷举（**416 个**），提取每个类代码里出现的域名并去重（**105 个**），用 `curl -sk -m 8` 并发探测首屏（忽略证书、带浏览器 UA），再按代码特征归类（继承 `Pan` / 出现云盘域名 → 网盘类；出现平台 API → 平台站；403 且正文含 `Just a moment` → Cloudflare；正文是 `Redirecting...` → JS 壳）。

| 归类 | 类数 | 说明 |
| --- | --- | --- |
| 无域名（运行时拼接/需解码） | 280 | 多为内部工具类、混淆辅助类，不是站点爬虫 |
| 网盘聚合 | 36 | 依赖云盘客户端 OAuth/转存/Local 代理，按既定口径搁置 |
| 域名可达但不宜转 | 33 | 见下，成人站/网盘搜索/直播导航/JS 壳/占位页 |
| 站点不可达 | 54 | 000 / 401 / 403 / 404 / 5xx，或 200 但正文不足 2 KB（停站占位） |
| 平台站 | 10 | bilibili / 爱奇艺 / 优酷 / YouTube / 豆瓣，需登录态或 wbi 类签名 |
| JS 挑战 / Cloudflare | 3 | 403 + `Just a moment`，按规范不绕过 |

**33 个「可达但不宜转」的分布**（不逐个转写的原因）：

- **成人站**（Top888、Netflav、JavBus、SeHuaTang、Maolv、Cable、Hdhive、Ppxzy、MiaoSou 等）：与本合集既有成人站同构，但多数已改版为 JS 壳或加 Cloudflare，且内容敏感，不新增。
- **网盘搜索/网盘直链**（HunHePan、DaPanSo、TZFile、YunSo、YunPanOne、Qianfan、XiaoZhang）：和已搁置的 36 个网盘类同因——详情给的是网盘链接，播放需云盘客户端，本合集已有 UP云搜/易搜/Gitcafe/Zhaozy/阿里盘搜 五个只做「搜索 + 链接」的源，够了。
- **直播导航**（Sports88、SportsKafei）：只提供赛事导航与 iframe 播放页，没有可直放的 m3u8，属「需 WebView 嗅探」类别。
- **JS 壳 / 占位页**（Xinshijue、Bdys01、Ying、AnimeHuazi、AppYQK、Bt0、Taohuazu 等）：首页正文仅 2~5 KB，靠 JS 跳转或已停更，选择器无从谈起。
- **非视频站**（Wallpaper 壁纸 API、PushShare 指向腾讯文档、protobuf.dev 是协议文档站）：不属于影视源范畴。

**两个「域名已被挪用」的实例**（提醒不要按旧域名判断站点性质）：

- `www.wo4k.net`：原 4K 影视站，现为某 VPN 的中英文落地页（首页 107 KB 全是 `/vpn/en/` 链接）。
- `www.czzy03.com`：302 到 `ww17.czzy03.com`，落地页是 GDPR 同意脚本 + 广告，无任何影视内容。

**结论**

- 这 4 个 jar 内**可转写的站点已被前十二批全部覆盖**（61 站）；剩余类要么天然不可转（网盘/平台/直播嗅探），要么站点已死或改版。
- 若后续还要继续扩展，只有三条路，且都被本项目的既定边界排除：**平台登录态**（bilibili/爱奇艺/优酷）、**云盘 OAuth 转存**、**Android WebView 嗅探**。
- 真正值得做的是「等待站点复活/换域后复探」：脚本已在 `tmp/sweep_input.json`（类→域名）与 `tmp/sweep_result.json`（探测结果）里留档，重跑一次探测即可知道哪些域名回来了。
