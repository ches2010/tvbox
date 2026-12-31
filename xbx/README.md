# xbx — CatVodSpider Python 爬虫合集

本目录是从 jar 反编译后转写的 **CatVodSpider Python 爬虫**（52 个站点）。

- `batch_config.json`：52 个站点的 TVBox / OK影视 配置；其中 `api` 为同目录相对路径 `./xxx_spider.py`
- `xxx_spider.py`：单文件爬虫（类名 `Spider`，继承 `BaseSpider`，同步入口，网络走 `self.net`）
- `README_转换说明.md`：各批转换记录、站点结构摘要、真实验证结果与已知限制
- `WORKLIST_剩余jar.md`：jar 盘点与剩余/搁置清单

可用地址：

- GitHub Pages：https://ches2010.github.io/tvbox/xbx/batch_config.json
- jsDelivr CDN：https://cdn.jsdelivr.net/gh/ches2010/tvbox@master/xbx/batch_config.json
- GitHub Raw：https://raw.githubusercontent.com/ches2010/tvbox/master/xbx/batch_config.json

## 部署说明

- 本目录放置 `xbx/.nojekyll`，确保 GitHub Pages 不经 Jekyll 处理、原样发布文件。
- 站点来源为 Settings → Pages 的「Deploy from a branch → master → / (root)」，每次推送到 master 自动重建。
