# MediaCrawler 停更后的替代：小红书、抖音、快手、B 站、微博、知乎按关键词批量导出内容和评论，不用登录

**Export posts and comments from 15 platforms by keyword to CSV: Xiaohongshu, Douyin, Bilibili, Weibo, TikTok, YouTube, X, Reddit and more.** [English](#english)

给一个关键词，一条命令把搜到的内容和每条下面的评论存成两张表。换平台只改一个词，表格的列都一样。**不用扫码登录，不用 Cookie，不用代理，不开浏览器**，不用装浏览器驱动和数据库；一个 Python 文件，只用标准库。

先报价再取，花多少有上限，中断了用同一条命令接着跑，取过的不再付费。数据来自 [DataXAPI](https://dataxapi.com/zh/?ref=gh-social-media-export)，按次付费，出错不收费：[免费拿 Key，注册送 $0.10 试用，不用绑卡](https://dataxapi.com/zh/signin/?button=gh-social-media-export)。

## 三步跑起来

装了 [uv](https://docs.astral.sh/uv/) 的不用下载代码：

```bash
uvx social-media-export search douyin 露营桌 --comments 1                               # 只报价，不取，不用 Key
export DATAXAPI_API_KEY=dx_...                                                          # https://dataxapi.com/zh/signin/?button=gh-social-media-export
uvx social-media-export search douyin 露营桌 --comments 1 --budget 0.06 --out dy --yes  # 真取：一页视频，每条带一页评论，试用金够跑
```

换平台只改一个词。小红书是 `search xiaohongshu 露营桌`：一页 20 篇 $0.02，加上 `--comments 1` 给每篇带一页评论，一共 $0.42。

也可以 `pipx install social-media-export`；或者只下载 [export.py](export.py) 一个文件，把命令里的 `uvx social-media-export` 换成 `python3 export.py`，Python 3.9 以上（Windows 用 `py export.py`）。

2026-12-30 真跑的一次（中间省略）：

```text
抖音视频搜索 1 次 × $0.02，抖音视频评论 约 8 次 × $0.002
大约 $0.036，最多 $0.06；预算 $0.06，到了就停。实际扣多少，跑完列出来。
露营桌 第 1 页：7 条
……
dy-内容.csv：7 条
dy-评论.csv：87 条
这次扣费 $0.034
```

`dy-内容.csv` 按收藏数排的前三行（表里还有编号、链接、作者、分享数）：

| 内容 | 赞 | 评论 | 收藏 | 发布时间 |
|---|---:|---:|---:|---|
| 一秒展开就可以用的户外小桌子 | 1491 | 152 | 939 | 2024-10-10 |
| 步林露营-全新设计的露营桌，自动升降快捷方便！ | 1163 | 108 | 573 | 2024-03-01 |
| 来了姊妹们出发去新疆的日子越来越近了，开始慢慢收拾起来 | 1688 | 522 | 394 | 2026-06-25 |

## 能导出什么

| 想要的 | 命令（前面加 `uvx social-media-export`） | 支持的平台 |
|---|---|---|
| 按关键词搜内容，连评论一起 | `search weibo 露营 考研 --pages 3 --comments 1` | 小红书、抖音、快手、B 站、微博、知乎、TikTok、YouTube、X、Reddit；公众号、视频号、Threads、LinkedIn、Pinterest 只有内容 |
| 一条内容的全部评论 | `comments douyin 视频链接 --pages 50` | 小红书、抖音、快手、B 站、微博、知乎回答、视频号、TikTok、YouTube、X、Reddit、Instagram、Facebook |
| 一个账号发过的作品 | `posts bilibili 8047632 --pages 5` | 小红书、抖音、快手、B 站、微博、知乎、公众号、视频号、TikTok、YouTube、X、Instagram、Threads、Reddit、Telegram |
| 知乎一个问题的回答 | `answers 55043447 --pages 3` | 知乎 |
| 公众号、知乎文章存成 Markdown | `articles 文章链接 文章链接` | 公众号、知乎 |
| 一个频道的视频字幕 | `transcripts youtube @TED` | YouTube |
| 视频弹幕 | `danmaku BV1ECeJ65EZS` | B 站 |
| 商品的价格和销量 | `products 露营桌` | 抖音商城 |
| 商品评价，可只要差评 | `reviews douyin 商品编号 --filter negative` | 抖音商城、亚马逊 |
| 视频号直播回放 | `replays 央视新闻` | 视频号 |

平台写英文：`xiaohongshu`、`douyin`、`kuaishou`、`bilibili`、`weibo`、`zhihu`、`wechat`（公众号）、`channels`（视频号）、`tiktok`、`youtube`、`x`、`reddit`、`instagram`、`threads`、`linkedin`、`pinterest`、`facebook`、`telegram`、`amazon`。

一次可以给多个词或链接；多的写进文件，一行一个，用 `@词表.txt`。上一步导出的 CSV 也能直接接着用：先 `search` 存出 `bs-内容.csv`，再 `comments bilibili @bs-内容.csv --pages 5`。

## 一次多少钱

一次就是一页，每个平台一页给多少条不一样。最后两列是 2026-12-25 用同一条命令搜“露营桌”、每条带一页评论的实际结果。

| 平台 | 搜索一页 | 评论一页 | 实际取到 | 实际扣费 |
|---|---|---|---|---:|
| 小红书 | $0.02，20 篇 | $0.02，约 10 条，最多 20 | 20 篇，161 条评论 | $0.42 |
| 抖音 | $0.02，约 8 个，最多 20 | $0.002，20 条 | 7 个，84 条评论 | $0.034 |
| 快手 | $0.02，约 10 个，最多 20 | $0.002，最多 40 条 | 10 个，118 条评论 | $0.04 |
| B 站 | $0.002，20 个 | $0.002，20 条 | 20 个，104 条评论 | $0.04 |
| 知乎 | $0.002，约 18 个，最多 20 | $0.002，约 10 条，最多 20 | 18 个回答，32 条评论 | $0.038 |
| TikTok | $0.002 | $0.002 | 30 个，382 条评论 | $0.062 |

别的也真跑过：一条微博的 10 页评论，200 条，$0.02；3 个 B 站视频的弹幕，3,692 条，$0.012；抖音商城一页商品带销量，10 个，$0.275。价格每次运行时从线上目录现读，不加 `--yes` 只报价。

## MediaCrawler 的功能，现在对应什么

MediaCrawler 的作者在 2026 年 12 月宣布永久停止维护，仓库已归档，代码全部删除，[只留下公告](https://github.com/NanmiCoder/MediaCrawler)（2026-12-25 读取）。

| MediaCrawler 里的用法 | 换成 |
|---|---|
| `--type search` 关键词搜索 | `search 平台 关键词` |
| `--type detail` 指定帖子的评论 | `comments 平台 链接或编号`，知乎写回答的链接 |
| `--type creator` 创作者主页 | `posts 平台 账号编号`，小红书、抖音也收主页链接 |
| 登录：扫码、Cookie、手机号 | 不需要，只要一把 Key |
| 存成 CSV、JSON | CSV；`<--out>.jsonl` 是每一页的完整返回 |
| 平台：小红书、抖音、快手、B 站、微博、知乎 | 都有，另加公众号、视频号和海外平台 |
| 贴吧 | 用接口 [`tieba.posts.search`](https://dataxapi.com/zh/apis/tieba/posts/search/?ref=gh-social-media-export) |

更细的说明：[MediaCrawler 停更删库了，用什么代替](https://github.com/data-x-api/dataxapi/blob/main/docs/zh/answers/mediacrawler-discontinued-what-to-use.md)。

## 导出的文件

都以 `--out` 开头，默认 `export`：

| 文件 | 是什么 |
|---|---|
| `export-内容.csv` | 编号、链接、类型、标题、正文、作者、发布时间、赞、评论、分享、收藏、播放，平台没有的留空 |
| `export-评论.csv` | 内容编号、评论编号、评论者、评论、赞、回复数、时间、IP 属地 |
| `export-回答.csv`、`-弹幕.csv`、`-商品.csv`、`-评价.csv`、`-直播回放.csv` | 用到哪种才有哪种 |
| `export/` | 文章的 Markdown、字幕的 txt 和 srt |
| `export.jsonl` | 进度，也是每一页的完整返回。断了接着取靠它 |

CSV 用 Excel 双击就能打开。

### 小红书笔记和一级评论怎么对上？

想找出哪些露营桌笔记下有人问尺寸，先查价。下面只读公开价目，不取笔记。确认预算后设置 `DATAXAPI_API_KEY`，在命令末尾加 `--yes` 才取数。

```sh
uvx social-media-export@1.0.0 search xiaohongshu 露营桌 --pages 1 --comments 1 --budget 0.42 --out desk
```

搜一页笔记，每篇不同的笔记再取一页一级评论。2026-12-25 这次实测花了 $0.42，得到 20 篇笔记和 161 行评论。用 `desk-内容.csv` 的「编号」对应 `desk-评论.csv` 的「内容编号」，按「内容编号 + 评论编号」去重。内容表的「评论」是计数。找尺寸问题时，筛评论表的「评论」正文，跳过空白。「回复数」只计数量，这两张表不含楼中楼正文。

## 常见问题

### 会不会封我的号？

不会，根本不用你的号。它只拿一把 DataXAPI 的 Key 调接口，不登录任何平台。

### 中断了、预算用完了怎么办？

同一条命令再跑一次，只取剩下的，取过的页不再付费。翻页位置保留 1 小时，隔久了换一个 `--out` 重取。预算不够就把 `--budget` 调大，不写是 $1。

### 能让 AI 替我跑吗？

能。把这句话发给 Claude Code、Codex 或 WorkBuddy：“读 https://github.com/data-x-api/social-media-export 的说明，把抖音上搜‘露营桌’的第一页视频和评论导出来。先报价，我同意了再加 `--yes`。”

### 要每天自动盯，不是导一次？

用 [social-media-monitor](https://github.com/data-x-api/social-media-monitor)：盯账号和关键词，新发的、涨得快的每天写成日报，推到飞书、企业微信、钉钉。

### 视频里说的话能导出来吗？

YouTube 字幕用上面的 `transcripts`；抖音、小红书、B 站、快手、视频号、TikTok 的，用 [bulk-video-transcripts](https://github.com/data-x-api/bulk-video-transcripts)。

## 说明

- 非官方项目，和上面这些平台没有关系。只取公开内容，请遵守法律和各平台规则，不要用来收集个人信息或骚扰他人。
- Key 只发给 `api.dataxapi.com`。
- 问题和建议[提 issue](https://github.com/data-x-api/social-media-export/issues)，或写信到 support@dataxapi.com。MIT 许可证。

## English

One command searches a platform for a keyword and saves the posts, and the comments under each, as two CSV files. The columns are the same on every platform: Xiaohongshu (RedNote), Douyin, Kuaishou, Bilibili, Weibo, Zhihu, WeChat Official Accounts, WeChat Channels, TikTok, YouTube, X, Reddit, Threads, LinkedIn and Pinterest. `--comments` adds the comments in the same run on Xiaohongshu, Douyin, Kuaishou, Bilibili, Weibo, Zhihu, TikTok, YouTube, X and Reddit. No login, no cookies, no proxies, no browser: one Python file, standard library only. It is also a replacement for MediaCrawler, whose author ended the project and removed its code in December 2026.

```bash
uvx social-media-export search tiktok "camping table" --comments 1          # the price, nothing is called
uvx social-media-export search tiktok "camping table" --comments 1 --yes    # 30 videos and 382 comments cost $0.062 on 2026-12-25
```

Prices are read from the live catalog before every run, `--budget` caps what a run may spend ($1 if you do not say), and the same command goes on after a break without paying for a page twice. Needs a [DataXAPI key](https://dataxapi.com/signin/?button=gh-social-media-export) in `DATAXAPI_API_KEY`: $0.10 of free trial credit, no card. The screen output and the column names are in Chinese.

### Match Xiaohongshu posts to top-level comments

To find which posts drew questions about camping table dimensions, check the price first. This command reads the public price list without fetching posts. Once you accept the budget, set `DATAXAPI_API_KEY` and append `--yes` to fetch one search page and one page of top-level comments per distinct post.

```sh
uvx social-media-export@1.0.0 search xiaohongshu "露营桌" --pages 1 --comments 1 --budget 0.42 --out desk
```

Our December 25, 2026 run returned 20 posts and 161 comment rows for $0.42. Match `编号` in `desk-内容.csv` to `内容编号` in `desk-评论.csv`. Deduplicate by `内容编号` + `评论编号`. The posts file uses `评论` for the count. Search the nonblank `评论` text in the comments file for questions. `回复数` counts replies. Their text is outside this export.
