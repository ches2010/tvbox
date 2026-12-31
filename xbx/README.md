# xbx — CatVodSpider Python 爬虫合集

本目录是从 jar 反编译后转写的 **CatVodSpider Python 爬虫**（52 个站点）。

- `batch_config.json`：52 个站点的 TVBox / OK影视 配置；其中 `api` 为同目录相对路径 `./xxx_spider.py`
- `xxx_spider.py`：单文件爬虫（类名 `Spider`，继承 `BaseSpider`，同步入口，网络走 `self.net`）
- `README_转换说明.md`：各批转换记录、站点结构摘要、真实验证结果与已知限制
- `WORKLIST_剩余jar.md`：jar 盘点与剩余/搁置清单

## 可用地址（2026-12-31 实测 HTTP 200）

- jsDelivr CDN（推荐）：https://cdn.jsdelivr.net/gh/ches2010/tvbox@master/xbx/batch_config.json
- GitHub Raw：https://raw.githubusercontent.com/ches2010/tvbox/master/xbx/batch_config.json
- GitHub Pages：**不可用**。本仓库是 `qist/tvbox` 的 fork，其 Actions / Pages 构建链路已被 GitHub 停用，
  站点仍停留在 2026-12-19 的旧快照，`xbx/` 下新文件经 `ches2010.github.io/tvbox/...` 访问会返回 404。

## 部署说明

- 已放置 `xbx/.nojekyll`，便于日后若要改回 Pages 时原样发布文件。
- 更新后如果 jsDelivr 仍是旧内容，属 CDN 缓存（`@master` 有缓存周期）；可改用固定 commit 的地址
  `https://cdn.jsdelivr.net/gh/ches2010/tvbox@<commit_sha>/xbx/batch_config.json`，或直接走 GitHub Raw。
