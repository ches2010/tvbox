# qist/tvbox 剩余 jar → Python 爬虫 工作清单

盘点时间：2026-12-24。数据来源：6 个 jar 的 `classes.dex` 里 `com/github/catvod/spider/*` 类名。

## 总览

| jar | 大小 | 类数（去重后） | 被哪些配置引用 | 已转 | 待转 | 基础类（不转） |
| --- | --- | --- | --- | --- | --- | --- |
| spider.jar | 1.7 MB | 130 | dianshi.json、jsm.json | 5 | 92 | 33 |
| pg_spider.jar | 2.9 MB | 148 | 0825.json、9918.json、js.json | 5 | 107 | 35 |
| pg23_spider.jar | 2.4 MB | 154 | 99188.json | 5 | 113 | 35 |
| custom_spider.jar | 262 KB | 40 | 0827.json | 3 | 6 | 31 |
| XBPQ_upgraded.jar | 647 KB | 15 | 0825.json | 2 | 7 | 6 |
| XYQ.jar | 385 KB | 37 | XYQ.json | 12 | 14 | 10 |

去重后**待转 211 个**爬虫类（同一个类可能同时出现在多个 jar 里）。

## 按主题分组（待转）

- **影视站**（71）：4KZhinan、AmuBiliV2、AppGet、AppYQK、BanYunDao、Bdys、Bdys01、BeiLeHu、BiliYS、Clg、Ddys、DianYingG、FourKHDR、Funletu、Gaoqing、GuiGui、Gulu、HDmoli、Hdh、Hdhive、HuaDu、Iqiyi、Jike、Jiohub、Jpys、KuLe、Libvio、LvDou、Maolv、Mayiys、MeijuMi、MeijuTT、Meijumi、MmYs、Moli、NanGua、NiNi、Olevod、PPMag、Ppxzy、QQ、Qianfan、RenRen、Sou4K、TTian、TongQu、Top888、Web1905、Wo4k、Wwys、XBPQ、XBPQParser、XBPQPlay、XBPQa、XBPQb、XBPQc、XBiu、XYQBiu、XYQBiuAL、XYQHikerAL、XiaoZhang、XingChen、XunleiPan、YD、YGP、Ying、YingShi、YingSo、YouKu、YunDuo、Zuise
- **其它/工具**（53）：ALLLive、AvTime、BLSGod、Bt0、Cable、Czsapp、Djuu、DongPian、Gxqvlj、Ikanbot、JavBus、JustLive、KubaCL、Netflav、PTT、QiShui、SeHuaTang、ShuangXing、TZFile、TuXiaoBei、Wallpaper、Xb6v、Xojav、YQKan、Yidong4K、Yj1211、Youtube、a、b、c、d、e、f、g、h、i、j、k、l、m、n、o、p、q、r、s、t、u、v、w、x、y、z
- **网盘/资源搜索**（52）：AliPS、AliShare、Alist、BtSearch、BtSow、DaPanSo、Duboku、HunHePan、MiaoSou、P115、P115Share、Pan、Pan123、PanAli、PanBaidu、PanGuangya、PanOrder、PanQuark、PanSearch、PanSou、PanTianyi、PanWebShare、PanWebShareHJ、PanWebShareLL、PanWebTz、PanXunlei、Panta、Panyq、PikPak、PikPakShare、PikaSo、PushShare、QuPanSo、Quark、QuarkPan、QuarkPanso、QuarkShare、Samba、SambaShare、TGYunPan、TGYunPanLocal、Taohuazu、Thunder、ThunderShare、UC、UCPan、UCShare、Wobg、Xpanpan、YunPan、YunPanOne、YunSo
- **动漫**（10）：AnimeBashi、AnimeGHG、AnimeGiri、AnimeHuazi、AnimeTsukimi、AnimeXifan、DDMJ、Dm84、Jojo、Xinshijue
- **短剧**（9）：AppDrama、Duanju、KanJuAI、KanJuMe、ShortHaokan、ShortHema、ShortQimao、ShortWeiguan、ShortXingya
- **音频**（8）：Kuwo、Pomo、QingtingFM、TingBokan、TingJinxia、TingShijie、TingTingyou、Yinyuetai
- **直播/体育**（8）：EightEight、Iktv、SportQiutong、Sports88、SportsFeiqiu、SportsGuazi、SportsKafei、YST

## 已完成（本会话）

| 爬虫 | Python 文件 | 说明 |
| --- | --- | --- |
| XYQHiker | xyqhiker_spider.py | 规则引擎（ext 规则 JSON 驱动） |
| New6v | new6v_spider.py | 单站·磁力/ed2k |
| Upyunso | upyunso_spider.py | 网盘搜索 |
| Yisou | yisou_spider.py | 网盘搜索·AES 解密 |
| Gitcafe | gitcafe_spider.py | 网盘搜索·token |
| Zhaozy | zhaozy_spider.py | 网盘搜索·列表页 |
| Mp4Mov | mp4mov_spider.py | 单站·AES 搜索签名 |
| Bili | bili_spider.py | B 站官方 Web API |
| Xunlei8 | xunlei8_spider.py | 单站·内置筛选 |
| SeedHub | seedhub_spider.py | 单站·Bing 站内搜 |
| AppYsV2 | appysv2_spider.py | appys API 采集 |
| AppYs | appys_spider.py | appys API + 解析接口适配 |
| MeijuMi | meijumi_spider.py | 单站·磁力/ed2k |
| MeijuTT | meijutt_spider.py | 单站·GBK 编码·磁力 |
| KubaCL | kubacl_spider.py | 单站·苹果CMS·GvodUrls 脚本解析 |
| BLSGod | blsgod_spider.py | 单站·磁力（detailContent 反编译失败，尽力还原） |
| AliPS | alips_spider.py | 网盘搜索·阿里盘搜 |
| JianPian | jianpian_spider.py | JSON API 站·JPAUTH 头·双线路 |
| Ikanbot | ikanbot_spider.py | 聚合站·榜单/片单/搜索 + getResN 播放 |
| Bdys | bdys_spider.py | HTML 模板站（detail/player 按常量还原） |
| Kuaikan | — | **待确认**：走 ctlook.facaishiyi.com 的 RSA+AES+MD5 签名，实测接口 404、HTTPS 握手异常，站点疑似已停 |

## 基础类（不建议单独转）

ACFun、AList、AiPan、Ali、App99、AppFQ、AppLY、AppQi、AppRJ、AppTe、AppV7、Baiku、Config、Danmu、Demo、Doll、Douban、Eighteen、Feiyu、FirstAid、Gz360、Hanime、Hxq、Init、JSDemo、Jable、JavDb、JianPian、Jianpian、KKPan、Kanqiu、Kugou、Local、LocalFile、Market、MiPan、Miss、Notice、PanUC、Proxy、Push、PushAgent、Qiwei、SP360、Spider、Star、StringUtil、UpYun、WebDAV、Wogg、XPath、XPathFilter、XPathMac、XPathMacFilter、XiaoZhiTiao、YiSo、Ysj

这些是 AList/网盘/代理/推送/本地文件/XPath 规则/市场/通知等公共能力，不是站点爬虫；
真要转的话工作量等同于再写一个框架，建议按需单独评估。

## 建议的推进顺序

1. **XYQ.jar 剩余**（已反编译，零成本）：AliPS、Bdys、Ddys、Czsapp、Ikanbot、KubaCL、MeijuMi、MeijuTT、SP360、Yj1211、BLSGod、XYQBiu、XYQBiuAL、XYQHikerAL
2. **网盘/资源搜索类**（跨 jar 复用度最高）：Pan*、Quark*、UC*、TGYun*、YunPan*、YunSo、PikPak*、Samba*、Ali*、Wobg、MiaoSou、PikaSo、BtSearch、BtSow、Taohuazu、Duboku
3. **短剧类**：Short*、Duanju、AppDrama、KanJu*、Hema、Xingya、Qimao、Weiguan、Haokan
4. **动漫类**：Anime*、Dm84、DDMJ、Jojo、Xinshijue
5. **直播/体育类**：*Live、Sport*、Iktv、YST、Qiutong、Feiqiu、Guazi、Kafei、EightEight
6. **音频类**：Ting*、Kuwo、QingtingFM、Yinyuetai、Pomo
7. **影视站类**（数量最大）：Bdys/Ddys/Jpys/Wwys/Mayiys/MmYs/YingShi/XingChen/Ppxzy/TTian/LvDou/Maolv/Zuise/PPMag/HuaDu/Iqiyi/YouKu 等

## 每个 jar 的完整类清单

### spider.jar（130 个类）

| 类 | 主题 | 状态 |
| --- | --- | --- |
| 4KZhinan | 影视站 | 待转 |
| ALLLive | 其它/工具 | 待转 |
| AmuBiliV2 | 影视站 | 待转 |
| AnimeBashi | 动漫 | 待转 |
| AnimeGHG | 动漫 | 待转 |
| AnimeGiri | 动漫 | 待转 |
| AnimeHuazi | 动漫 | 待转 |
| AnimeTsukimi | 动漫 | 待转 |
| AnimeXifan | 动漫 | 待转 |
| AppDrama | 短剧 | 待转 |
| AppGet | 影视站 | 待转 |
| AppYQK | 影视站 | 待转 |
| BanYunDao | 影视站 | 待转 |
| BeiLeHu | 影视站 | 待转 |
| BiliYS | 影视站 | 待转 |
| Czsapp | 其它/工具 | 待转 |
| DianYingG | 影视站 | 待转 |
| Djuu | 其它/工具 | 待转 |
| DongPian | 其它/工具 | 待转 |
| Duboku | 网盘/资源搜索 | 待转 |
| GuiGui | 影视站 | 待转 |
| Gulu | 影视站 | 待转 |
| HDmoli | 影视站 | 待转 |
| Ikanbot | 其它/工具 | 待转 |
| Jike | 影视站 | 待转 |
| Jpys | 影视站 | 待转 |
| KanJuAI | 短剧 | 待转 |
| KanJuMe | 短剧 | 待转 |
| KuLe | 影视站 | 待转 |
| Kuwo | 音频 | 待转 |
| Libvio | 影视站 | 待转 |
| MeijuMi | 影视站 | 待转 |
| Pan | 网盘/资源搜索 | 待转 |
| Pan123 | 网盘/资源搜索 | 待转 |
| PanAli | 网盘/资源搜索 | 待转 |
| PanBaidu | 网盘/资源搜索 | 待转 |
| PanGuangya | 网盘/资源搜索 | 待转 |
| PanOrder | 网盘/资源搜索 | 待转 |
| PanQuark | 网盘/资源搜索 | 待转 |
| PanSou | 网盘/资源搜索 | 待转 |
| PanTianyi | 网盘/资源搜索 | 待转 |
| PanWebShare | 网盘/资源搜索 | 待转 |
| PanWebShareHJ | 网盘/资源搜索 | 待转 |
| PanWebShareLL | 网盘/资源搜索 | 待转 |
| PanWebTz | 网盘/资源搜索 | 待转 |
| PanXunlei | 网盘/资源搜索 | 待转 |
| Pomo | 音频 | 待转 |
| QiShui | 其它/工具 | 待转 |
| QingtingFM | 音频 | 待转 |
| QuPanSo | 网盘/资源搜索 | 待转 |
| QuarkPan | 网盘/资源搜索 | 待转 |
| RenRen | 影视站 | 待转 |
| Samba | 网盘/资源搜索 | 待转 |
| ShortHaokan | 短剧 | 待转 |
| ShortHema | 短剧 | 待转 |
| ShortQimao | 短剧 | 待转 |
| ShortWeiguan | 短剧 | 待转 |
| ShortXingya | 短剧 | 待转 |
| ShuangXing | 其它/工具 | 待转 |
| Sou4K | 影视站 | 待转 |
| SportQiutong | 直播/体育 | 待转 |
| Sports88 | 直播/体育 | 待转 |
| SportsFeiqiu | 直播/体育 | 待转 |
| SportsGuazi | 直播/体育 | 待转 |
| SportsKafei | 直播/体育 | 待转 |
| TingBokan | 音频 | 待转 |
| TingJinxia | 音频 | 待转 |
| TingShijie | 音频 | 待转 |
| TingTingyou | 音频 | 待转 |
| TongQu | 影视站 | 待转 |
| TuXiaoBei | 其它/工具 | 待转 |
| UCPan | 网盘/资源搜索 | 待转 |
| Wallpaper | 其它/工具 | 待转 |
| Web1905 | 影视站 | 待转 |
| Wwys | 影视站 | 待转 |
| XBPQ | 影视站 | 待转 |
| XBPQPlay | 影视站 | 待转 |
| XBPQa | 影视站 | 待转 |
| XBPQb | 影视站 | 待转 |
| XBPQc | 影视站 | 待转 |
| XingChen | 影视站 | 待转 |
| XunleiPan | 影视站 | 待转 |
| YGP | 影视站 | 待转 |
| YST | 直播/体育 | 待转 |
| Yidong4K | 其它/工具 | 待转 |
| Youtube | 其它/工具 | 待转 |
| YunDuo | 影视站 | 待转 |
| a | 其它/工具 | 待转 |
| b | 其它/工具 | 待转 |
| c | 其它/工具 | 待转 |
| d | 其它/工具 | 待转 |
| e | 其它/工具 | 待转 |
| ACFun | 其它/工具 | 基础类·不转 |
| AiPan | 其它/工具 | 基础类·不转 |
| App99 | 其它/工具 | 基础类·不转 |
| AppFQ | 其它/工具 | 基础类·不转 |
| AppLY | 其它/工具 | 基础类·不转 |
| AppQi | 其它/工具 | 基础类·不转 |
| AppRJ | 其它/工具 | 基础类·不转 |
| AppTe | 其它/工具 | 基础类·不转 |
| AppV7 | 其它/工具 | 基础类·不转 |
| AppYsV2 | 其它/工具 | 已转 |
| Baiku | 其它/工具 | 基础类·不转 |
| Bili | 其它/工具 | 已转 |
| Config | 其它/工具 | 基础类·不转 |
| Danmu | 其它/工具 | 基础类·不转 |
| Demo | 其它/工具 | 基础类·不转 |
| Douban | 其它/工具 | 基础类·不转 |
| Feiyu | 其它/工具 | 基础类·不转 |
| FirstAid | 其它/工具 | 基础类·不转 |
| Gz360 | 其它/工具 | 基础类·不转 |
| Hxq | 其它/工具 | 基础类·不转 |
| Init | 其它/工具 | 基础类·不转 |
| JSDemo | 其它/工具 | 基础类·不转 |
| JianPian | 其它/工具 | 基础类·不转 |
| KKPan | 其它/工具 | 基础类·不转 |
| Kugou | 其它/工具 | 基础类·不转 |
| LocalFile | 其它/工具 | 基础类·不转 |
| Market | 其它/工具 | 基础类·不转 |
| MiPan | 其它/工具 | 基础类·不转 |
| New6v | 其它/工具 | 已转 |
| PanUC | 网盘/资源搜索 | 基础类·不转 |
| Proxy | 其它/工具 | 基础类·不转 |
| Push | 其它/工具 | 基础类·不转 |
| Qiwei | 其它/工具 | 基础类·不转 |
| SP360 | 其它/工具 | 基础类·不转 |
| SeedHub | 其它/工具 | 已转 |
| Spider | 其它/工具 | 基础类·不转 |
| Wogg | 其它/工具 | 基础类·不转 |
| Xunlei8 | 其它/工具 | 已转 |

### pg_spider.jar（148 个类）

| 类 | 主题 | 状态 |
| --- | --- | --- |
| AliShare | 网盘/资源搜索 | 待转 |
| AvTime | 其它/工具 | 待转 |
| BLSGod | 其它/工具 | 待转 |
| Bdys01 | 影视站 | 待转 |
| Bt0 | 其它/工具 | 待转 |
| BtSearch | 网盘/资源搜索 | 待转 |
| BtSow | 网盘/资源搜索 | 待转 |
| Cable | 其它/工具 | 待转 |
| Clg | 影视站 | 待转 |
| Czsapp | 其它/工具 | 待转 |
| DDMJ | 动漫 | 待转 |
| DaPanSo | 网盘/资源搜索 | 待转 |
| Ddys | 影视站 | 待转 |
| Dm84 | 动漫 | 待转 |
| Duanju | 短剧 | 待转 |
| EightEight | 直播/体育 | 待转 |
| FourKHDR | 影视站 | 待转 |
| Funletu | 影视站 | 待转 |
| Gaoqing | 影视站 | 待转 |
| Gxqvlj | 其它/工具 | 待转 |
| Hdh | 影视站 | 待转 |
| HuaDu | 影视站 | 待转 |
| HunHePan | 网盘/资源搜索 | 待转 |
| Iktv | 直播/体育 | 待转 |
| Iqiyi | 影视站 | 待转 |
| JavBus | 其它/工具 | 待转 |
| Jiohub | 影视站 | 待转 |
| Jojo | 动漫 | 待转 |
| JustLive | 其它/工具 | 待转 |
| Libvio | 影视站 | 待转 |
| LvDou | 影视站 | 待转 |
| Maolv | 影视站 | 待转 |
| Mayiys | 影视站 | 待转 |
| Meijumi | 影视站 | 待转 |
| MiaoSou | 网盘/资源搜索 | 待转 |
| MmYs | 影视站 | 待转 |
| Moli | 影视站 | 待转 |
| Netflav | 其它/工具 | 待转 |
| NiNi | 影视站 | 待转 |
| Olevod | 影视站 | 待转 |
| P115 | 网盘/资源搜索 | 待转 |
| P115Share | 网盘/资源搜索 | 待转 |
| PPMag | 影视站 | 待转 |
| PTT | 其它/工具 | 待转 |
| PanSearch | 网盘/资源搜索 | 待转 |
| PanSou | 网盘/资源搜索 | 待转 |
| Panta | 网盘/资源搜索 | 待转 |
| Panyq | 网盘/资源搜索 | 待转 |
| PikPak | 网盘/资源搜索 | 待转 |
| PikPakShare | 网盘/资源搜索 | 待转 |
| PikaSo | 网盘/资源搜索 | 待转 |
| Ppxzy | 影视站 | 待转 |
| PushShare | 网盘/资源搜索 | 待转 |
| QQ | 影视站 | 待转 |
| Qianfan | 影视站 | 待转 |
| Quark | 网盘/资源搜索 | 待转 |
| QuarkPanso | 网盘/资源搜索 | 待转 |
| QuarkShare | 网盘/资源搜索 | 待转 |
| Samba | 网盘/资源搜索 | 待转 |
| SambaShare | 网盘/资源搜索 | 待转 |
| SeHuaTang | 其它/工具 | 待转 |
| TGYunPan | 网盘/资源搜索 | 待转 |
| TGYunPanLocal | 网盘/资源搜索 | 待转 |
| TTian | 影视站 | 待转 |
| TZFile | 其它/工具 | 待转 |
| Taohuazu | 网盘/资源搜索 | 待转 |
| Thunder | 网盘/资源搜索 | 待转 |
| ThunderShare | 网盘/资源搜索 | 待转 |
| Top888 | 影视站 | 待转 |
| UC | 网盘/资源搜索 | 待转 |
| UCShare | 网盘/资源搜索 | 待转 |
| Wo4k | 影视站 | 待转 |
| Wobg | 网盘/资源搜索 | 待转 |
| XBPQParser | 影视站 | 待转 |
| Xb6v | 其它/工具 | 待转 |
| XiaoZhang | 影视站 | 待转 |
| Xinshijue | 动漫 | 待转 |
| Xojav | 其它/工具 | 待转 |
| Xpanpan | 网盘/资源搜索 | 待转 |
| YD | 影视站 | 待转 |
| YQKan | 其它/工具 | 待转 |
| Ying | 影视站 | 待转 |
| YingShi | 影视站 | 待转 |
| YingSo | 影视站 | 待转 |
| Yinyuetai | 音频 | 待转 |
| YouKu | 影视站 | 待转 |
| Youtube | 其它/工具 | 待转 |
| YunPan | 网盘/资源搜索 | 待转 |
| YunPanOne | 网盘/资源搜索 | 待转 |
| YunSo | 网盘/资源搜索 | 待转 |
| Zuise | 影视站 | 待转 |
| a | 其它/工具 | 待转 |
| b | 其它/工具 | 待转 |
| c | 其它/工具 | 待转 |
| d | 其它/工具 | 待转 |
| e | 其它/工具 | 待转 |
| f | 其它/工具 | 待转 |
| g | 其它/工具 | 待转 |
| h | 其它/工具 | 待转 |
| i | 其它/工具 | 待转 |
| j | 其它/工具 | 待转 |
| k | 其它/工具 | 待转 |
| l | 其它/工具 | 待转 |
| m | 其它/工具 | 待转 |
| n | 其它/工具 | 待转 |
| o | 其它/工具 | 待转 |
| p | 其它/工具 | 待转 |
| AList | 其它/工具 | 基础类·不转 |
| Ali | 网盘/资源搜索 | 基础类·不转 |
| AppYsV2 | 其它/工具 | 已转 |
| Bili | 其它/工具 | 已转 |
| Config | 其它/工具 | 基础类·不转 |
| Demo | 其它/工具 | 基础类·不转 |
| Doll | 其它/工具 | 基础类·不转 |
| Douban | 其它/工具 | 基础类·不转 |
| Eighteen | 其它/工具 | 基础类·不转 |
| FirstAid | 其它/工具 | 基础类·不转 |
| Hanime | 其它/工具 | 基础类·不转 |
| Init | 其它/工具 | 基础类·不转 |
| JSDemo | 其它/工具 | 基础类·不转 |
| Jable | 其它/工具 | 基础类·不转 |
| JavDb | 其它/工具 | 基础类·不转 |
| Jianpian | 其它/工具 | 基础类·不转 |
| Kanqiu | 其它/工具 | 基础类·不转 |
| Kuaikan | 其它/工具 | 待确认 |
| Kugou | 其它/工具 | 基础类·不转 |
| Local | 其它/工具 | 基础类·不转 |
| LocalFile | 其它/工具 | 基础类·不转 |
| Market | 其它/工具 | 基础类·不转 |
| Miss | 其它/工具 | 基础类·不转 |
| Notice | 其它/工具 | 基础类·不转 |
| Proxy | 其它/工具 | 基础类·不转 |
| Push | 其它/工具 | 基础类·不转 |
| SeedHub | 其它/工具 | 已转 |
| Star | 其它/工具 | 基础类·不转 |
| StringUtil | 其它/工具 | 基础类·不转 |
| UpYun | 其它/工具 | 基础类·不转 |
| WebDAV | 其它/工具 | 基础类·不转 |
| Wogg | 其它/工具 | 基础类·不转 |
| XPath | 其它/工具 | 基础类·不转 |
| XPathFilter | 其它/工具 | 基础类·不转 |
| XPathMac | 其它/工具 | 基础类·不转 |
| XPathMacFilter | 其它/工具 | 基础类·不转 |
| XiaoZhiTiao | 其它/工具 | 基础类·不转 |
| Xunlei8 | 其它/工具 | 已转 |
| YiSo | 其它/工具 | 基础类·不转 |
| Ysj | 影视站 | 基础类·不转 |
| Zhaozy | 其它/工具 | 已转 |

### pg23_spider.jar（154 个类）

| 类 | 主题 | 状态 |
| --- | --- | --- |
| AliShare | 网盘/资源搜索 | 待转 |
| AvTime | 其它/工具 | 待转 |
| BLSGod | 其它/工具 | 待转 |
| Bdys01 | 影视站 | 待转 |
| Bt0 | 其它/工具 | 待转 |
| BtSearch | 网盘/资源搜索 | 待转 |
| BtSow | 网盘/资源搜索 | 待转 |
| Cable | 其它/工具 | 待转 |
| Clg | 影视站 | 待转 |
| Czsapp | 其它/工具 | 待转 |
| DDMJ | 动漫 | 待转 |
| DaPanSo | 网盘/资源搜索 | 待转 |
| Ddys | 影视站 | 待转 |
| Dm84 | 动漫 | 待转 |
| Duanju | 短剧 | 待转 |
| EightEight | 直播/体育 | 待转 |
| FourKHDR | 影视站 | 待转 |
| Funletu | 影视站 | 待转 |
| Gaoqing | 影视站 | 待转 |
| Gxqvlj | 其它/工具 | 待转 |
| Hdhive | 影视站 | 待转 |
| HuaDu | 影视站 | 待转 |
| HunHePan | 网盘/资源搜索 | 待转 |
| Ikanbot | 其它/工具 | 待转 |
| Iktv | 直播/体育 | 待转 |
| Iqiyi | 影视站 | 待转 |
| JavBus | 其它/工具 | 待转 |
| Jiohub | 影视站 | 待转 |
| Jojo | 动漫 | 待转 |
| JustLive | 其它/工具 | 待转 |
| Libvio | 影视站 | 待转 |
| LvDou | 影视站 | 待转 |
| Maolv | 影视站 | 待转 |
| Mayiys | 影视站 | 待转 |
| MeijuTT | 影视站 | 待转 |
| Meijumi | 影视站 | 待转 |
| MiaoSou | 网盘/资源搜索 | 待转 |
| MmYs | 影视站 | 待转 |
| Moli | 影视站 | 待转 |
| NanGua | 影视站 | 待转 |
| Netflav | 其它/工具 | 待转 |
| NiNi | 影视站 | 待转 |
| PPMag | 影视站 | 待转 |
| PanSearch | 网盘/资源搜索 | 待转 |
| PanSou | 网盘/资源搜索 | 待转 |
| Panta | 网盘/资源搜索 | 待转 |
| Panyq | 网盘/资源搜索 | 待转 |
| PikPak | 网盘/资源搜索 | 待转 |
| PikPakShare | 网盘/资源搜索 | 待转 |
| PikaSo | 网盘/资源搜索 | 待转 |
| Ppxzy | 影视站 | 待转 |
| PushShare | 网盘/资源搜索 | 待转 |
| QQ | 影视站 | 待转 |
| Qianfan | 影视站 | 待转 |
| Quark | 网盘/资源搜索 | 待转 |
| QuarkPanso | 网盘/资源搜索 | 待转 |
| QuarkShare | 网盘/资源搜索 | 待转 |
| Samba | 网盘/资源搜索 | 待转 |
| SambaShare | 网盘/资源搜索 | 待转 |
| SeHuaTang | 其它/工具 | 待转 |
| TTian | 影视站 | 待转 |
| TZFile | 其它/工具 | 待转 |
| Taohuazu | 网盘/资源搜索 | 待转 |
| Thunder | 网盘/资源搜索 | 待转 |
| ThunderShare | 网盘/资源搜索 | 待转 |
| Top888 | 影视站 | 待转 |
| UC | 网盘/资源搜索 | 待转 |
| Wo4k | 影视站 | 待转 |
| Wobg | 网盘/资源搜索 | 待转 |
| XBPQParser | 影视站 | 待转 |
| Xb6v | 其它/工具 | 待转 |
| XiaoZhang | 影视站 | 待转 |
| Xinshijue | 动漫 | 待转 |
| Xojav | 其它/工具 | 待转 |
| Xpanpan | 网盘/资源搜索 | 待转 |
| YD | 影视站 | 待转 |
| YQKan | 其它/工具 | 待转 |
| Ying | 影视站 | 待转 |
| YingShi | 影视站 | 待转 |
| YingSo | 影视站 | 待转 |
| Yinyuetai | 音频 | 待转 |
| YouKu | 影视站 | 待转 |
| Youtube | 其它/工具 | 待转 |
| YunPan | 网盘/资源搜索 | 待转 |
| YunPanOne | 网盘/资源搜索 | 待转 |
| YunSo | 网盘/资源搜索 | 待转 |
| Zuise | 影视站 | 待转 |
| a | 其它/工具 | 待转 |
| b | 其它/工具 | 待转 |
| c | 其它/工具 | 待转 |
| d | 其它/工具 | 待转 |
| e | 其它/工具 | 待转 |
| f | 其它/工具 | 待转 |
| g | 其它/工具 | 待转 |
| h | 其它/工具 | 待转 |
| i | 其它/工具 | 待转 |
| j | 其它/工具 | 待转 |
| k | 其它/工具 | 待转 |
| l | 其它/工具 | 待转 |
| m | 其它/工具 | 待转 |
| n | 其它/工具 | 待转 |
| o | 其它/工具 | 待转 |
| p | 其它/工具 | 待转 |
| q | 其它/工具 | 待转 |
| r | 其它/工具 | 待转 |
| s | 其它/工具 | 待转 |
| t | 其它/工具 | 待转 |
| u | 其它/工具 | 待转 |
| v | 其它/工具 | 待转 |
| w | 其它/工具 | 待转 |
| x | 其它/工具 | 待转 |
| y | 其它/工具 | 待转 |
| z | 其它/工具 | 待转 |
| AList | 其它/工具 | 基础类·不转 |
| Ali | 网盘/资源搜索 | 基础类·不转 |
| AppYsV2 | 其它/工具 | 已转 |
| Bili | 其它/工具 | 已转 |
| Config | 其它/工具 | 基础类·不转 |
| Demo | 其它/工具 | 基础类·不转 |
| Doll | 其它/工具 | 基础类·不转 |
| Douban | 其它/工具 | 基础类·不转 |
| Eighteen | 其它/工具 | 基础类·不转 |
| FirstAid | 其它/工具 | 基础类·不转 |
| Hanime | 其它/工具 | 基础类·不转 |
| Init | 其它/工具 | 基础类·不转 |
| JSDemo | 其它/工具 | 基础类·不转 |
| Jable | 其它/工具 | 基础类·不转 |
| JavDb | 其它/工具 | 基础类·不转 |
| Jianpian | 其它/工具 | 基础类·不转 |
| Kanqiu | 其它/工具 | 基础类·不转 |
| Kuaikan | 其它/工具 | 待确认 |
| Kugou | 其它/工具 | 基础类·不转 |
| Local | 其它/工具 | 基础类·不转 |
| LocalFile | 其它/工具 | 基础类·不转 |
| Market | 其它/工具 | 基础类·不转 |
| Miss | 其它/工具 | 基础类·不转 |
| Notice | 其它/工具 | 基础类·不转 |
| Proxy | 其它/工具 | 基础类·不转 |
| Push | 其它/工具 | 基础类·不转 |
| SeedHub | 其它/工具 | 已转 |
| Star | 其它/工具 | 基础类·不转 |
| StringUtil | 其它/工具 | 基础类·不转 |
| UpYun | 其它/工具 | 基础类·不转 |
| WebDAV | 其它/工具 | 基础类·不转 |
| Wogg | 其它/工具 | 基础类·不转 |
| XPath | 其它/工具 | 基础类·不转 |
| XPathFilter | 其它/工具 | 基础类·不转 |
| XPathMac | 其它/工具 | 基础类·不转 |
| XPathMacFilter | 其它/工具 | 基础类·不转 |
| XiaoZhiTiao | 其它/工具 | 基础类·不转 |
| Xunlei8 | 其它/工具 | 已转 |
| YiSo | 其它/工具 | 基础类·不转 |
| Ysj | 影视站 | 基础类·不转 |
| Zhaozy | 其它/工具 | 已转 |

### custom_spider.jar（40 个类）

| 类 | 主题 | 状态 |
| --- | --- | --- |
| Dm84 | 动漫 | 待转 |
| JustLive | 其它/工具 | 待转 |
| PTT | 其它/工具 | 待转 |
| PanSearch | 网盘/资源搜索 | 待转 |
| PanSou | 网盘/资源搜索 | 待转 |
| Xb6v | 其它/工具 | 待转 |
| AList | 其它/工具 | 基础类·不转 |
| Ali | 网盘/资源搜索 | 基础类·不转 |
| AppYsV2 | 其它/工具 | 已转 |
| Bili | 其它/工具 | 已转 |
| Doll | 其它/工具 | 基础类·不转 |
| Douban | 其它/工具 | 基础类·不转 |
| Eighteen | 其它/工具 | 基础类·不转 |
| FirstAid | 其它/工具 | 基础类·不转 |
| Hanime | 其它/工具 | 基础类·不转 |
| Init | 其它/工具 | 基础类·不转 |
| JSDemo | 其它/工具 | 基础类·不转 |
| Jable | 其它/工具 | 基础类·不转 |
| JavDb | 其它/工具 | 基础类·不转 |
| Jianpian | 其它/工具 | 基础类·不转 |
| Kanqiu | 其它/工具 | 基础类·不转 |
| Kugou | 其它/工具 | 基础类·不转 |
| Local | 其它/工具 | 基础类·不转 |
| Market | 其它/工具 | 基础类·不转 |
| Miss | 其它/工具 | 基础类·不转 |
| Notice | 其它/工具 | 基础类·不转 |
| Proxy | 其它/工具 | 基础类·不转 |
| Push | 其它/工具 | 基础类·不转 |
| Star | 其它/工具 | 基础类·不转 |
| UpYun | 其它/工具 | 基础类·不转 |
| WebDAV | 其它/工具 | 基础类·不转 |
| Wogg | 其它/工具 | 基础类·不转 |
| XPath | 其它/工具 | 基础类·不转 |
| XPathFilter | 其它/工具 | 基础类·不转 |
| XPathMac | 其它/工具 | 基础类·不转 |
| XPathMacFilter | 其它/工具 | 基础类·不转 |
| XiaoZhiTiao | 其它/工具 | 基础类·不转 |
| YiSo | 其它/工具 | 基础类·不转 |
| Ysj | 影视站 | 基础类·不转 |
| Zhaozy | 其它/工具 | 已转 |

### XBPQ_upgraded.jar（15 个类）

| 类 | 主题 | 状态 |
| --- | --- | --- |
| XBPQ | 影视站 | 待转 |
| XBPQParser | 影视站 | 待转 |
| XBiu | 影视站 | 待转 |
| Youtube | 其它/工具 | 待转 |
| a | 其它/工具 | 待转 |
| b | 其它/工具 | 待转 |
| c | 其它/工具 | 待转 |
| AList | 其它/工具 | 基础类·不转 |
| Ali | 网盘/资源搜索 | 基础类·不转 |
| AppYs | 其它/工具 | 已转 |
| AppYsV2 | 其它/工具 | 已转 |
| Init | 其它/工具 | 基础类·不转 |
| LocalFile | 其它/工具 | 基础类·不转 |
| Proxy | 其它/工具 | 基础类·不转 |
| PushAgent | 其它/工具 | 基础类·不转 |

### XYQ.jar（37 个类）

| 类 | 主题 | 状态 |
| --- | --- | --- |
| AliPS | 网盘/资源搜索 | 待转 |
| Alist | 网盘/资源搜索 | 待转 |
| BLSGod | 其它/工具 | 待转 |
| Bdys | 影视站 | 待转 |
| Czsapp | 其它/工具 | 待转 |
| Ddys | 影视站 | 待转 |
| Ikanbot | 其它/工具 | 待转 |
| KubaCL | 其它/工具 | 待转 |
| MeijuMi | 影视站 | 待转 |
| MeijuTT | 影视站 | 待转 |
| XYQBiu | 影视站 | 待转 |
| XYQBiuAL | 影视站 | 待转 |
| XYQHikerAL | 影视站 | 待转 |
| Yj1211 | 其它/工具 | 待转 |
| AppYs | 其它/工具 | 已转 |
| AppYsV2 | 其它/工具 | 已转 |
| Bili | 其它/工具 | 已转 |
| Gitcafe | 其它/工具 | 已转 |
| Init | 其它/工具 | 基础类·不转 |
| JianPian | 其它/工具 | 基础类·不转 |
| Kuaikan | 其它/工具 | 待确认 |
| LocalFile | 其它/工具 | 基础类·不转 |
| Mp4Mov | 其它/工具 | 已转 |
| New6v | 其它/工具 | 已转 |
| Proxy | 其它/工具 | 基础类·不转 |
| PushAgent | 其它/工具 | 基础类·不转 |
| SP360 | 其它/工具 | 基础类·不转 |
| SeedHub | 其它/工具 | 已转 |
| Upyunso | 其它/工具 | 已转 |
| XPath | 其它/工具 | 基础类·不转 |
| XPathFilter | 其它/工具 | 基础类·不转 |
| XPathMac | 其它/工具 | 基础类·不转 |
| XPathMacFilter | 其它/工具 | 基础类·不转 |
| XYQHiker | 影视站 | 已转 |
| Xunlei8 | 其它/工具 | 已转 |
| Yisou | 其它/工具 | 已转 |
| Zhaozy | 其它/工具 | 已转 |


---

# 进度更新（本会话）

- ✅ SP360（360kan）— 已转换并真实 API 验证。
- ✅ Yj1211（直播聚合）— 已转换，站点不可达需 App 实测。
- ✅ Ddys（低端影视）— 已转换，站点不可达需 App 实测。
- ⛔ Czsapp（厂长资源）— 受阻未转换：dncry JS 混淆需 JS 引擎（Chaquopy 无），站点不可达无法取样逆向。
- batch_config.json 现含 23 站（新增 csp_SP360PY/csp_YJ1211PY/csp_DdysPY）。

XYQ.jar 剩余待转：XYQBiu、XYQHikerAL、XYQBiuAL（及 Czsapp 待逆向）。


## 剩余类可转换性评估（本会话末）

| 类 | 大小 | 入口方法 | 评估 |
| --- | --- | --- | --- |
| Alist | 16KB | 全 5 个 | ⚠️ 多服务器配置型：base URL 来自 ext，`m6()` 把配置串解析成 `f10`（C0191 列表），依赖 C0191/C0166/C0184 辅助类与用户自有 Alist 服务器；无测试服务器、辅助类不在本文件内，纯 Python 难以可靠还原 → 搁置 |
| XYQBiu | 237KB | 全 5 个 + homeVideoContent | ⛔ 网盘蜘蛛（alipan/aliyundrive + OCR + getm3u8），体量与 PushAgent(171KB) 同级，涉及 OAuth/token/M3U8，工作量极大 → 搁置 |
| XYQHikerAL | 8KB | 仅 detailContent | ➖ 非独立蜘蛛，是 XYQHiker 的 detail 解析变体（"AL"），已并入 xyqhiker_spider.py 范畴 → 无需单独转 |
| XYQBiuAL | 8KB | 仅 detailContent | ➖ 同上，XYQBiu 的 detail 解析变体 → 待 XYQBiu 主体转换时一并处理 |
| Czsapp | 29KB | 全 5 个 | ⛔ dncry JS 反爬需 JS 引擎（Chaquopy 无），站点不可达无法取样 → 搁置 |
| Kuaikan | — | — | ⛔ RSA+AES 签名协议，站点 404 疑似停服 → 此前已搁置 |

**结论**：XYQ.jar 中"易转"的独立影视/直播/网盘搜索蜘蛛已全部完成（23 个）。剩余均为：需用户配置（Alist）、超大体量网盘（XYQBiu）、JS 反爬（Czsapp）、已停服（Kuaikan）、或非独立辅助类（XYQHikerAL/XYQBiuAL）。这些要么需要额外条件（JS 引擎/用户服务器/人工逆向），要么工作量远超单轮预算，故本轮如实搁置，不假造成功。


## 第五批：custom_spider.jar（新增）

- ✅ Dm84 动漫（dm84_spider.py）— 已转换，语法/加载通过；站点连接被重置，需 App 实测。
- 已下载并反编译 custom_spider.jar（tmp/custom_spider.jar → tmp/out_custom），字符串明文、含 merge/* 库。
- 该 jar 其余待转候选：PanSearch、PanSou、Kugou、Kanqiu、JustLive、Hanime、Xb6v、Star、Ysj、Wogg、
  Jable、JavDb、Doll、Eighteen、FirstAid、Miss、PTT、Market、Duan…（按体积与可转性排序，后续批次推进）。
- batch_config.json 现含 24 站（新增 csp_Dm84PY）。


## 第五批续：custom_spider.jar（本轮又完成 11 个）

- ✅ Hanime（hanime_spider.py）
- ✅ Jable（jable_spider.py）
- ✅ JavDb（javdb_spider.py）
- ✅ MissAV（miss_spider.py）
- ✅ 18AV（eighteen_spider.py）
- ✅ PTT（ptt_spider.py）
- ✅ Douban（douban_spider.py，列表型，原 jar 无详情/播放）
- ✅ Star（star_spider.py）
- ✅ Ysj（ysj_spider.py）
- ✅ JustLive（justlive_spider.py）
- ✅ Xb6v（xb6v_spider.py，jar 的 homeContent 仅字节码，按字节码还原）

公共前导同步修 3 处选择器缺陷（纯类选择器标签匹配、多 class 支持、括号内空格切分），并已覆盖全部 39 个文件。

### 搁置清单（custom_spider.jar 剩余）

| 类 | 原因 |
| --- | --- |
| Ali / PanSearch / PanSou / UpYun / XiaoZhiTiao / YiSo / Zhaozy / Wogg | 依赖 Ali 云盘客户端（OAuth/转存/Local 代理，关键方法未反编译） |
| Market | Android 剪贴板/下载对话框 |
| WebDAV / AList | 需用户服务器与 ext 配置 |
| Local / Proxy / Push / Notice / Init / JSDemo / XPath* | 基础类/应用组件 |
| AppYsV2 / Bili / Jianpian / YiSo / Zhaozy | 与已交付重复 |

batch_config.json 现含 39 站。


## 第六批：spider.jar / pg23_spider.jar 盘点（本会话）

- 已下载并反编译：`XBPQ_upgraded.jar`（不全，仅确认是 WebView 嗅探器）、`spider.jar`（完成，121 个类）、`pg23_spider.jar`（完成，146 个类）；`pg_spider.jar` 反编译超时未完成。
- ✅ 新交付 7 个：BeiLeHu、QingtingFM、Web1905、YST、Djuu、ShortWeiguan、TingBokan。
- ⛔ 不可转：XBPQParser（Android WebView/X5 嗅探）、ALLLive（依赖本机 127.0.0.1:5266 IPTV 服务与本地 token 文件）。
- ➖ 与已交付重复：Sports88（= kanqiu 变体）、MeijuMi（= meijumi）、Douban/FirstAid/Dm84/Doll/Hanime/Jable/JavDb/Miss/Eighteen/PTT/Star/Kugou/Kanqiu/JustLive/Xb6v 等一批同名类。
- ⏸ 继承 `Pan` 的网盘系（Baiku/KuLe/GuiGui/QuPanSo/PanBaidu/PanAli/PanQuark/PanUC/PanXunlei/PanTianyi/PanGuangya/Pan123/PanSou/MiPan/Qiwei/PanWebShare*/New6v/Wogg/SeedHub/Libvio 等）同 Ali 系列，需网盘客户端能力 → 搁置。
- ⏸ 大体量待转：Hxq(122KB)、AppYsV2(58KB)、Bili(53KB)、QiShui(47KB)、Gulu(44KB)、AnimeGHG(39KB)、Duboku(35KB)、Config(33KB)、AppV7(30KB)、App99(28KB)、DongPian(25KB)、KanJuAI(25KB)、AppQi(24KB)、AppGet(21KB)、JianPian(21KB)、Feiyu(19KB)、BiliYS(18KB)、Kuwo(17KB)、YGP(15KB)、TingJinxia(15KB)、ACFun(14KB)、ShortHema(14KB)、AppYQK(14KB)、Xunlei8(14KB)、Kugou(14KB)、AppRJ(13KB)、ShortQimao(13KB)、AnimeXifan(13KB)、Jpys(13KB)、KanJuMe(12KB)、TuXiaoBei(12KB)、TongQu(12KB)、XingChen(11KB)、ShuangXing(11KB)、AppTe(13KB) 等。
- pg23 新站候选（未转）：AvTime、Bdys01、Bt0、BtSearch、BtSow、Cable、Clg、DaPanSo、Duanju、EightEight、FourKHDR、Funletu、Gaoqing、Gxqvlj、Hdhive、HuaDu、HunHePan、Iktv、Iqiyi、JavBus、Jiohub、LvDou、Maolv、Mayiys、MiaoSou、MmYs、Moli、NanGua、Netflav、NiNi、Olevod、Panta、Panyq、PikaSo、Ppxzy、Qianfan、SeHuaTang、TTian、TZFile、Taohuazu、Top888、Wo4k、Wobg。
- batch_config.json 现含 46 站。


### 第六批真实网络复核（补充）

- ✅ 真实出网验证通过：BeiLeHu（首页/分类/详情/播放）、QingtingFM（分类/详情/播放/搜索）、YST（分类/详情/播放）、Djuu（目录/列表/详情/播放/搜索）、ShortWeiguan（分类/详情/播放/搜索）、TingBokan（分类/详情/播放/搜索）。
- Grand：Web1905 首页/分类/详情/搜索通过；**播放签名接口实测恒返回 `StatusCode 407 该URL已经失效`**（多影片、带 cookie、两种编码写法都试过），播放不可用，已写入 README 限制。
- 现状：46 个爬虫 / 46 站，`batch_config.json` 已登记，全部 `py_compile` + 加载通过。


## 第七批：pg23_spider.jar 新站（Zuise / Moli）

- 解码 pg23 的 XOR 字符串（`L0.a.b(byte[], byte[])`）→ `tmp/pg23_dec11b/`，并据此筛新站。
- ✅ Zuise（zuise.co）— 首页/分类/详情/搜索/播放均真实请求验证通过。
- ✅ HDmoli（hdmoli.com）— 首页/分类/翻页/详情/搜索真实通过；站点已改网盘资源，播放给网盘链接。
- ⛔ 站点已死不可转：Duanju、HuaDu、Cable、Libvio、JavBus、Netflav、Panta、Ppxzy、Hdhive、NiNi、Gaoqing、
  Gxqvlj、Maolv、SeHuaTang、Wo4k、Top888、YingShi、Yinyuetai、Wogg、Xojav、8Eight、Mayiys、NanGua、Bt0、
  4KHDR、Taohuazu、Jiohub 等。
- batch_config.json 现含 48 站（新增 csp_ZuisePY / csp_MoliPY）。


## 第八批：spider.jar 大体量（Duboku / TingJinxia / DongPian / KanJuAI）

- ✅ Duboku（独播库，api.dbokutv.com）：签名 + id 编码全部还原；接口有 417 频率限制。
- ✅ TingJinxia（堇夏听书，m.ting15.com）：POST body 必须 dict 形态，已加 audio 回退。
- ✅ DongPian（懂片帝）与 ✅ KanJuAI（看剧AI）：HMAC-SHA256 签名 + 匿名会话 cookie + resolve→resolve-line 取 m3u8。
- 站点不可达未转：Hxq、YunDuo、QiShui、Gulu、AnimeGHG、AppV7、App99、AppDrama、Feiyu、YGP、Kuwo 等。
- batch_config.json 现含 52 站。


## 第九批：pg23/spider.jar 存活新站（AV时间 / 看剧Me）

- ✅ **AV时间（avtime.tv，pg23_spider.jar → AvTime）**：macCMS + wntheme27；首页 72 条、6 个顶层分类（chsub/chinese/japan/japanun/oversea/ani）→ 子分类 folder、分类 `/vodshow/{tid}--------{pg}---/` 第 1/2 页（pagecount 665）、搜索 `/vodsearch/-------------/?wd=` 两页（pagecount 452）、详情 `/vodplay/{id}-{sid}-{nid}/`、播放取 `var player_aaaa` 的 `url`（m3u8）。
- ✅ **看剧Me（yunqiapi.kanju.me，spider.jar → KanJuMe）**：纯 JSON API + AES-256-CBC 签名（`sign = iv + base64(AES(JSON{version,appId,uuid,timestamp}, key, iv))`），响应 `obj` 前 16 字符为 IV、其余 base64 密文；`/v1-0/category` 8 类、`/v1-0/vods/by-category` 15 条/页（pages 2537）、`/v1-0/vods/detail/{id}` 5 线路 × 34 集、`/v2-0/vods/parse` 返回 mp4、`/v1-0/vods/by-name` 搜索 7 条。
- ⛔ 探测后未转（本轮）：AppTe（接口全返“暂无数据”）、AnimeHuazi（剧集 url 全空 + 搜索需验证码）、XiaoZhang/AiPan/Funletu（网盘分享聚合，依赖云盘 OAuth）、Wobg/Wogg、Jojo、Ying、Clg、BtSow、MiaoSou、YQKan、Pikaso、Xpanpan、TZFile（域名不可达/403）、DaPanSo、YunSo、HunHePan、YunPanOne、MmYs（网盘/论坛，按口径搁置）。
- batch_config.json 现含 **54 站**（新增 csp_AvTimePY / csp_KanJuMePY）。


## 第十批：spider.jar 存活新站（梨园荟 / GirigiriLove / 星辰影视）

- ✅ **梨园荟·戏曲（fly.daoran.tv，spider.jar → AppLY）**：全 POST JSON + 固定 `md5` 头；81 分类、分类 20 条/页（45 页）、详情 2 集、播放 m3u8；无搜索接口。
- ✅ **GirigiriLove（m3u8.girigirilove.com，spider.jar → AnimeGiri）**：macCMS 风格 JSON（likeList / Vod.get_list / Vod.get_detail）；首页 10 条、分类 159 页、搜索 3 条、详情 2 集、播放 m3u8；封面需用 jpg.girigirilove.com。
- ✅ **星辰影视（www.ixcyy.tv，spider.jar → XingChen）**：HTML 站；分类 1265 页、搜索 10 条、详情字段齐全、播放取页内 m3u8；首页已改静态壳，首页推荐退化为「电影」第一页。
- ⛔ 探测后未转：TongQu（boosj.com 超时）、YQKan（txapi1.dbdd1.com DNS 不解析）、AnimeXifan（api.xifanacg.com 网络不可达）、AnimeTsukimi（tsukimi.cc DNS 不可用）、AnimeHuazi（剧集 url 空 + 搜索需验证码）、AppTe（接口全返“暂无数据”）、ACFun / BiliYS / Kuwo（平台签名重、量大，继续留待后续）、ShortQimao（qmplaylet 域名下发可用，但解析链长，下一批再做）。
- batch_config.json 现含 **57 站**（新增 csp_AppLYPY / csp_AnimeGiriPY / csp_XingChenPY）。


## 第十一批：spider.jar 短剧与音乐（七猫短剧 / 酷我音乐）

- ✅ **七猫短剧（qmplaylet，spider.jar → ShortQimao）**：域名下发 + `qm-params` 字符替换表 + 双 md5 签名全部还原；195 分类、分类 14 条/页、详情 80 集、搜索 10 条、播放 m3u8。
- ✅ **酷我音乐（kuwo.cn，spider.jar → Kuwo）**：歌手维度；10 分类、分类 30 条/页（56 页）、详情取到 200 首（wapi 429 限流，已加重试退避）、搜索 30 条、播放 mp3 直链。
- ⛔ 本轮未做：ACFun（接口可用但签名与分片逻辑重，留待后续）、BiliYS（bilibili 需 wbi 签名/登录态）、TongQu / YQKan / AnimeXifan / AnimeTsukimi（域名不可达或超时，本轮复测仍失败）。
- batch_config.json 现含 **59 站**（新增 csp_ShortQimaoPY / csp_KuwoPY）。


## 第十二批：spider.jar（ACFun / 兔小贝儿歌）

- ✅ **ACFun（www.acfun.cn，spider.jar → ACFun）**：导航 12 类、首页排行 30 条、分类 29 条/页（POST 表单）、详情 videoInfo 截取、播放 720p m3u8；无搜索、无弹幕代理。
- ✅ **兔小贝儿歌（bd.tuxiaobei.com，spider.jar → TuXiaoBei）**：4 大类 + 44 小类、大类 30 条/页、小类专题 266 条、详情 mp4、搜索可用。
- ⛔ 本轮未做：BiliYS（bilibili 需 wbi 签名/登录态）、Czsapp（czzy03.com，源码里 URL 全在运行时解密，另有 AES+md5 播放解析，成本高）、Kuaikan（ctlook.facaishiyi.com 主动断连）、Xinshijue（www.80yy3.com 证书校验失败）。
- batch_config.json 现含 **61 站**（新增 csp_ACFunPY / csp_TuXiaoBeiPY）。


## 第十三批：全量评估（无新增可转站）

- 穷举剩余未转类 **416 个**、去重域名 **105 个**，并发探测后归类：无域名 280、网盘聚合 36、可达但不宜转 33、不可达 54、平台站 10、Cloudflare/JS 3。
- 「可达但不宜转」的 33 个集中在：成人站、网盘搜索（HunHePan/DaPanSo/TZFile/YunSo/YunPanOne/Qianfan/XiaoZhang）、直播导航（Sports88/SportsKafei）、JS 壳或占位页（Xinshijue/Bdys01/Ying/AnimeHuazi/AppYQK/Bt0/Taohuazu）、非视频站（Wallpaper/腾讯文档/protobuf）。
- 记录两个「域名被挪用」：wo4k.net 现为 VPN 落地页；czzy03.com 302 到广告页。
- 结论：4 个 jar 内可转写的站点已全部覆盖（61 站）；后续扩展只能走平台登录态 / 云盘 OAuth / WebView 嗅探三类被排除的路径，或等站点换域后复探（探测输入与结果已留档 `tmp/sweep_input.json` / `tmp/sweep_result.json`）。
- batch_config.json 维持 **61 站**，本轮不新增。
