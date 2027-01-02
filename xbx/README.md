# xbx — CatVodSpider Python 爬虫合集

> 最近更新：2027-01-02 03:40 UTC（第十三批：jar 内可转池评估收尾，维持 61 站）

本目录是从 jar 反编译后转写的 **CatVodSpider Python 爬虫**（61 个站点）。

- `batch_config.json`：61 个站点的 TVBox / OK影视 配置；其中 `api` 为同目录相对路径 `./xxx_spider.py`
- `xxx_spider.py`：单文件爬虫（类名 `Spider`，继承 `BaseSpider`，同步入口，网络走 `self.net`）
- `README_转换说明.md`：各批转换记录、站点结构摘要、真实验证结果与已知限制（含第十三批全量评估）
- `WORKLIST_剩余jar.md`：jar 盘点与剩余/搁置清单

## 可用地址（2027-01-02 实测 HTTP 200，内容与本地逐字节一致）

- GitHub Pages（推荐）：https://ches2010.github.io/tvbox/xbx/batch_config.json
- jsDelivr CDN：https://cdn.jsdelivr.net/gh/ches2010/tvbox@master/xbx/batch_config.json
- GitHub Raw：https://raw.githubusercontent.com/ches2010/tvbox/master/xbx/batch_config.json

## 部署说明（重要）

- **仓库根目录必须有 `.nojekyll`**（已放在 `/.nojekyll`，不是 `xbx/.nojekyll`）。
  没有它时，Pages 的「Deploy from a branch」会判定站点需要一次 Jekyll 构建步骤，而该步骤依赖 Actions
  （本仓库 Actions 当前不可用），于是站点不会更新；放上根 `.nojekyll` 后 Pages 走静态直发，
  不需要 Actions，推送即部署。
- 不要删除根 `.nojekyll`，也不要把 Pages 来源改回「GitHub Actions」。
- 推送到 master 后约十几秒由 `github-pages[bot]` 自动部署；实测部署可能落后一个提交，
  因此连续多次推送后建议再补一个文档提交并核对文件大小（`etag` 末段十六进制 = 字节数）。
- 核对命令：`https://api.github.com/repos/ches2010/tvbox/deployments?environment=github-pages&per_page=1`。
- 更新后若 jsDelivr 仍是旧内容，属 CDN 缓存（`@master` 有缓存周期），可改用固定 commit 地址
  `https://cdn.jsdelivr.net/gh/ches2010/tvbox@<commit_sha>/xbx/batch_config.json`，或直接走 GitHub Raw / Pages。
