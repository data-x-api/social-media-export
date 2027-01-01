#!/usr/bin/env python3
"""一个脚本导出十几个平台的公开数据：搜索结果带评论、账号作品、知乎回答、公众号和知乎文章、YouTube 字幕、B 站弹幕、商品评价。

    python3 export.py search xiaohongshu 露营 --comments 1             # 只报价，不调用
    python3 export.py search xiaohongshu 露营 --comments 1 --yes       # 真跑：搜一页笔记，每篇再取一页评论
    python3 export.py comments weibo 5352434046339577 --pages 5 --yes
    python3 export.py posts bilibili 8047632 --pages 2 --yes
    python3 export.py answers 55043447 --yes                           # 知乎一个问题的回答
    python3 export.py articles https://mp.weixin.qq.com/s/xxxx --yes   # 公众号、知乎文章存成 Markdown
    python3 export.py transcripts youtube @TED --yes                   # 一个频道最近的视频，字幕存成 txt 和 srt
    python3 export.py danmaku BV1ECeJ65EZS --yes
    python3 export.py products 露营桌 --yes                            # 抖音商品的价格和销量
    python3 export.py reviews douyin 3770433022927700342 --filter negative --yes
    python3 export.py replays 央视新闻 --yes                           # 视频号直播回放

一次可以给多个词、链接或编号，也可以写 @文件名：一行一个，或这个脚本导出的 CSV。
价格和每页条数从线上目录现取，先报大约多少、最多多少，--budget 封顶。
每取完一页就记进 <--out>.jsonl，表和文件都从它生成。中断了用同一条命令再跑，从没取完的地方接着取；24 小时内，断在半路的那一页也不会再扣一次。
翻页位置保留 1 小时。要重新取一份，换一个 --out。不登录任何平台，不用 Cookie。
只用 Python 标准库，3.9 以上。
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shlex
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

BASE = "https://api.dataxapi.com/v1/"
EN = "--english" in sys.argv[1:]  # 脚本加了 --english，屏幕输出和表头就用英文
LIST_PARAMS = {"ids", "keywords"}  # 带这两个参数时用 POST 和 JSON 请求体


def say(zh: str, en: str) -> str:
    return en if EN else zh


class Stay(HTTPRedirectHandler):
    """不跟跳转：urllib 跳到别的域名也会带着 Key。"""

    def redirect_request(self, *_):
        return None


urlopen = build_opener(Stay).open


class ApiError(Exception):
    code: str | None = None  # 接口回的错误代码，比如 not_found


class Api:
    def __init__(self, source: str, key: str | None = None):
        self.key = key if key is not None else os.environ.get("DATAXAPI_API_KEY", "")
        self.source = source
        self.calls, self.charged = 0, Decimal(0)

    def _paid(self, body: dict) -> Decimal:
        meta = body.get("meta") or {}
        amount = (meta.get("billing") or {}).get("amount")
        if meta.get("replayed") and body.get("request_id"):  # 重发要回来的是上次的结果，扣费记在上次那笔上
            ask = Request(f"{BASE}calls/{body['request_id']}", headers={"Authorization": f"Bearer {self.key}", "User-Agent": self.source})
            try:
                with urlopen(ask, timeout=30) as response:
                    amount = (json.load(response).get("data") or {}).get("charged", amount)
            except (OSError, ValueError, HTTPException):
                pass
        return Decimal(str(amount or 0))

    def call(self, endpoint: str, *, max_price: str | None = None, idempotency_key: str | None = None, **params) -> dict:
        params = {k: v for k, v in params.items() if v not in (None, "", [])}
        url = BASE + endpoint.replace(".", "/")
        headers = {
            "Authorization": f"Bearer {self.key}",
            "X-Source": self.source,
            "User-Agent": self.source,
            "Idempotency-Key": idempotency_key or str(uuid.uuid4()),  # 重试时用同一个，保证最多扣一次；自己给一个，中断后重跑也只扣一次
        }
        if max_price is not None:
            headers["X-Max-Price"] = max_price  # 这次可能超过它就拒绝执行，不扣费
        if LIST_PARAMS & params.keys():
            request = Request(url, data=json.dumps(params).encode(), headers={**headers, "Content-Type": "application/json"}, method="POST")
        else:
            request = Request(url + ("?" + urlencode(params) if params else ""), headers=headers)
        for last in (False, True):
            self.calls += 1
            wait = 3
            try:
                with urlopen(request, timeout=120) as response:
                    body = json.load(response)
                self.charged += self._paid(body)
                return body
            except HTTPError as error:
                try:
                    answer = json.load(error)
                except (OSError, ValueError, HTTPException):
                    answer = {}
                if not last and (error.code in (429, 500, 502, 503, 504) if "retry" not in answer else answer["retry"] in ("yes", "once", "same_key")):
                    wait = min(int(answer.get("retry_after_seconds") or 3), 60)
                else:
                    if answer.get("charged") is True:
                        self.charged += Decimal(str(answer.get("amount") or 0))
                    failed = ApiError(answer.get(say("message_zh", "message")) or answer.get("message") or f"HTTP {error.code}")
                    failed.code = answer.get("code")
                    raise failed from error
            except (OSError, ValueError, HTTPException) as error:  # 断线，或回答没收全：用同一个编号再要一次
                if last:
                    raise ApiError(say(f"没收到完整回答：{error}。这一次扣没扣，在控制台的用量里看", f"no complete answer received: {error}. Whether it was charged is in your console, under usage")) from error
            time.sleep(wait)
        raise AssertionError


def cell(value):
    """写进表格的一格。= + - @ 开头的文字（前面有空格也算），Excel 会当公式算，前面加个单引号；数字照旧。"""
    return "'" + value if isinstance(value, str) and re.match(r"\s*(?![+-]\d+(\.\d+)?$)[=+\-@＝＋－＠]", value) else value


def need_key(sign_up: str) -> None:
    if not os.environ.get("DATAXAPI_API_KEY"):
        sys.exit(say(f"先设置 DATAXAPI_API_KEY。还没有 Key：{sign_up}（免费试用最多 333 次，不用绑卡）",
                     f"Set DATAXAPI_API_KEY first. No key yet: {sign_up.replace('/zh/', '/')} (free trial of up to 333 calls, no card)"))


# 导出
SOURCE = "gh-social-media-export"
SIGN_UP = f"https://dataxapi.com/zh/signin/?button={SOURCE}"
SEARCH = {
    "xiaohongshu": "xiaohongshu.notes.search", "douyin": "douyin.videos.search", "kuaishou": "kuaishou.videos.search", "bilibili": "bilibili.videos.search",
    "weibo": "weibo.posts.search", "zhihu": "zhihu.posts.search", "wechat": "wechat.posts.search", "channels": "wechat_channels.videos.search",
    "tiktok": "tiktok.videos.search", "youtube": "youtube.videos.search", "x": "x.posts.search", "reddit": "reddit.posts.search",
    "threads": "threads.posts.search", "linkedin": "linkedin.posts.search", "pinterest": "pinterest.pins.search",
}
COMMENTS = {
    "xiaohongshu": "xiaohongshu.notes.comments.list", "douyin": "douyin.videos.comments.list", "kuaishou": "kuaishou.videos.comments.list",
    "bilibili": "bilibili.videos.comments.list", "weibo": "weibo.posts.comments.list", "zhihu": "zhihu.answers.comments.list",
    "channels": "wechat_channels.videos.comments.list", "tiktok": "tiktok.videos.comments.list", "youtube": "youtube.videos.comments.list",
    "x": "x.posts.replies.list", "reddit": "reddit.posts.comments.list", "instagram": "instagram.posts.comments.list", "facebook": "facebook.posts.comments.list",
}
POSTS = {
    "xiaohongshu": "xiaohongshu.users.notes.list", "douyin": "douyin.users.videos.list", "kuaishou": "kuaishou.users.videos.list", "bilibili": "bilibili.users.videos.list",
    "weibo": "weibo.users.posts.list", "zhihu": "zhihu.users.answers.list", "wechat": "wechat_mp.accounts.articles.list", "channels": "wechat_channels.users.videos.list",
    "tiktok": "tiktok.users.videos.list", "youtube": "youtube.channels.videos.list", "x": "x.users.posts.list", "instagram": "instagram.users.posts.list",
    "threads": "threads.users.posts.list", "reddit": "reddit.users.posts.list", "telegram": "telegram.channels.messages.list",
}
REVIEWS = {"douyin": "douyin.shop.products.reviews.list", "amazon": "amazon.products.reviews.list"}
WITH_COMMENTS = {platform for platform in COMMENTS if platform != "channels"}  # 视频号搜到的编号，评论接口不认
FOUND, DETAIL = "douyin.shop.products.search", "douyin.shop.products.get"
ACCOUNTS, REPLAYS = "wechat_channels.users.search", "wechat_channels.users.live_replays.list"
VIDEO, DANMAKU = "bilibili.videos.get", "bilibili.videos.danmaku.list"
TRANSCRIPT, WECHAT, ZHIHU = "youtube.videos.transcript.get", "wechat_mp.articles.get", "zhihu.articles.get"
# 只收编号的接口，从链接里认出编号。
IN_LINK = {"bilibili": r"(BV\w{10})", "zhihu": r"/answer/(\d+)", "x": r"/status/(\d+)", "facebook": r"/(\d{8,})", "amazon": r"/(?:dp|product|gp/product)/(\w{10})"}
# 每张表的表头，和它在返回里的位置。没有的字段留空。
POST = {"编号": "id", "链接": "url", "类型": "type", "标题": "title", "正文": "text", "作者": "author.name", "发布时间": "published_at",
        "赞": "metrics.likes", "评论": "metrics.comments", "分享": "metrics.shares", "收藏": "metrics.favorites", "播放": "metrics.views"}
PRODUCT = {"编号": "id", "链接": "url", "商品": "title", "价格": "price", "原价": "original_price", "币种": "currency", "已售": "metrics.sold", "评价数": "metrics.reviews",
           "店铺": "shop.name"}
TABLES = {
    "内容": POST, "回答": POST, "视频": POST, "搜索": PRODUCT,
    "评论": {"内容编号": "post_id", "评论编号": "id", "评论者": "author.name", "评论": "text", "赞": "metrics.likes", "回复数": "metrics.comments", "时间": "published_at",
           "IP 属地": "ext.ip_location"},
    "评价": {"商品编号": "product_id", "评价编号": "id", "评分": "rating", "评价": "text", "时间": "published_at", "买的款式": "variant", "店家回复": "ext.shop_reply"},
    "弹幕": {"视频": "video", "第几秒": "start", "弹幕": "text", "发送时间": "published_at", "编号": "id"},
    "直播回放": {"编号": "id", "标题": "text", "账号": "author.name", "开播时间": "published_at", "时长（秒）": "ext.duration", "赞": "metrics.likes", "评论": "metrics.comments",
             "转发": "metrics.shares", "收藏": "metrics.favorites"},
}

contracts: dict[str, dict] = {}


def contract(endpoint: str) -> dict:
    """接口现在的参数、价格和每页条数。不用 Key，不收费。"""
    if endpoint not in contracts:
        with urlopen(Request(f"{BASE}catalog/capabilities/{endpoint}", headers={"User-Agent": SOURCE}), timeout=60) as response:
            contracts[endpoint] = json.load(response)["data"]["capability"]
    return contracts[endpoint]


def price(endpoint: str) -> Decimal:
    return Decimal(contract(endpoint)["pricing"]["max_charge"])


def at(item: dict, path: str):
    for name in path.split("."):
        item = item.get(name) if isinstance(item, dict) else None
    return item


class Job:
    """一次导出：预算和进度。不同的内容同时取，同一条内容一页接一页。"""

    def __init__(self, out: str, budget: Decimal):
        self.log, self.budget, self.spent, self.unsure = Path(f"{out}.jsonl"), budget, Decimal(0), Decimal(0)
        self.lock, self.busy, self.problems, self.over = threading.Lock(), {}, [], 0
        self.pages: dict[str, list[dict]] = {}
        self.failed: dict[str, int] = {}
        self.run = str(uuid.uuid4())
        lines = self.log.read_text("utf-8").split("\n") if self.log.exists() else []
        for line in lines:
            try:
                page = json.loads(line)
            except ValueError:
                continue  # 上次写到一半断了的那行
            if "run" in page:
                self.run = page["run"]
            elif "failed" in page:
                self.failed[page["failed"]] = self.failed.get(page["failed"], 0) + 1
            else:
                self.pages.setdefault(page["key"], []).append(page)
        self.write({"run": self.run}, before="\n" if lines and lines[-1] else "")

    def write(self, line: dict, before: str = "") -> None:
        with self.log.open("a", encoding="utf-8") as f:
            f.write(f"{before}{json.dumps(line, ensure_ascii=False)}\n")

    def call(self, endpoint: str, what: str, asked: dict) -> dict | None:
        """取一次。先按最高价占住预算，回来再按实际扣的改；没等到回答、说不清扣没扣的，占住不放。"""
        most = price(endpoint)
        with self.lock:
            if self.spent + most > self.budget:
                self.over += 1
                return None
            self.spent += most
        api, paid, page = Api(SOURCE), None, json.dumps([endpoint, asked], sort_keys=True)
        try:
            # 同一份进度里的同一页用同一个幂等键：断在半路再跑，扣过的不会再扣。明确没取成的，下次换一个键重新取
            key = uuid.uuid5(uuid.UUID(self.run), f"{self.failed.get(page, 0)} {page}")
            body = api.call(endpoint, max_price=str(most), idempotency_key=str(key), **asked)
            paid = api.charged
            return body
        except ApiError as error:
            if error.code and error.code not in ("call_in_progress", "settlement_unknown"):
                paid = api.charged
                with self.lock:
                    self.failed[page] = self.failed.get(page, 0) + 1
                    self.write({"failed": page})
            if error.code == "not_found":
                self.problems.append(f"{what}：取不到，内容删了、设成了私密、没开放，或编号不对")
                return {"data": {"items": []}}
            late = error.code in ("cursor_expired", "cursor_invalid")
            self.problems.append(f"{what}：{'离上一页超过一小时，接不上了。换一个 --out 从第一页重新取' if late else error}")
            return None
        finally:
            with self.lock:
                if paid is None:
                    self.unsure += most
                else:
                    self.spent += paid - most

    def fetch(self, endpoint: str, target: dict, what: str, pages: int = 1, table: str = "", fill: dict | None = None, view: str = "full") -> list[dict]:
        """取前几页，取过的不再取。返回这几页的条目。"""
        key = json.dumps([endpoint, target], ensure_ascii=False, sort_keys=True)
        with self.lock:
            busy = self.busy.setdefault(key, threading.Lock())
        with busy:
            done = self.pages.setdefault(key, [])
            while len(done) < pages and (not done or done[-1]["next"]):
                named = f"{what} 第 {len(done) + 1} 页" if table else what
                body = self.call(endpoint, named, {**target, "view": view, **({"cursor": done[-1]["next"]} if done else {})})
                if body is None:
                    break
                data = body["data"]
                items = data["items"] if "items" in data else [data["item"]]
                page = {"key": key, "endpoint": endpoint, "what": what, "table": table, "next": (body.get("page") or {}).get("next_cursor"),
                        "items": [{**(fill or {}), **{k: v for k, v in item.items() if v is not None}} for item in items]}
                with self.lock:
                    self.write(page)
                done.append(page)
                if table:
                    print(f"{named}：{len(items)} 条", file=sys.stderr, flush=True)
            return [item for page in done[:pages] for item in page["items"]]

    def got(self, *endpoints: str) -> list[dict]:
        return [item for pages in list(self.pages.values()) for page in pages if page["endpoint"] in endpoints for item in page["items"]]


def save(path: Path, rows: list[list]) -> str:
    """先写到旁边，写完再换上：中途断了，原来的表还在。"""
    part = Path(f"{path}.part")
    with part.open("w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerows([map(cell, row) for row in rows])
    part.replace(path)
    return f"{path}：{len(rows) - 1} 条"


def write_tables(job: Job, out: str) -> list[str]:
    """从进度里的全部页生成各张表。一条也没取到的不写。"""
    wrote = []
    for name, columns in TABLES.items():
        rows, seen = [], set()
        for pages in job.pages.values():
            for page in pages:
                for item in page["items"] if page["table"] == name else []:
                    if (page["what"], item["id"]) not in seen:
                        seen.add((page["what"], item["id"]))
                        rows.append([page["what"], *(at(item, path) for path in columns.values())])
        if rows:
            wrote.append(save(Path(f"{out}-{name}.csv"), [["来源", *columns], *rows]))
    listed = {item["id"]: item.get("price") for item in job.got(FOUND)}
    products = {item["id"]: {**item, "price": item.get("price") or listed.get(item["id"])} for item in job.got(DETAIL)}  # 有的商品页不带价格，用搜索结果里的标价
    if products:
        most = sorted(products.values(), key=lambda item: -(at(item, "metrics.sold") or 0))
        wrote.append(save(Path(f"{out}-商品.csv"), [list(PRODUCT), *([at(item, path) for path in PRODUCT.values()] for item in most)]))
    return wrote


def stamp(seconds: float) -> str:
    ms = round(seconds * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def write_files(job: Job, out: str) -> list[str]:
    """文章一篇一个 Markdown，字幕一个视频一份 txt 和一份 srt。"""
    folder, names = Path(out), set()
    for item in job.got(WECHAT, ZHIHU):
        folder.mkdir(exist_ok=True)
        title, by, day = item.get("title") or "无标题", at(item, "author.name") or "", (item.get("published_at") or "")[:10]
        clean = re.sub(r'[\\/:*?"<>|\s]+', " ", title).strip()[:60]
        name = base = f"{day} {clean}".strip()
        count = 1
        while name.lower() in names:  # 同一天的同名文章
            count += 1
            name = f"{base} ({count})"
        names.add(name.lower())
        head = "\n".join(["---", *(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in (("title", title), ("author", by))), f"date: {day}", f"source: {item.get('url') or ''}", "---"])
        (folder / f"{name}.md").write_text(f"{head}\n\n# {title}\n\n{item.get('text') or ''}\n", "utf-8")
    for item in job.got(TRANSCRIPT):
        folder.mkdir(exist_ok=True)
        name = f"{item['post_id']}.{item.get('lang') or 'und'}"
        names.add(name)
        (folder / f"{name}.txt").write_text(item.get("text") or "", "utf-8")
        (folder / f"{name}.srt").write_text("\n".join(f"{n}\n{stamp(s['start'])} --> {stamp(s['end'])}\n{s['text']}\n" for n, s in enumerate(item.get("segments") or [], 1)), "utf-8")
    return [f"{folder}/：{len(names)} 份"] if names else []


def each(work, targets: list) -> list:
    with ThreadPoolExecutor(6) as pool:
        return list(pool.map(work, targets))


def lines(path: Path) -> list[str]:
    """名单文件一行一个；这个脚本导出的 CSV，取里面的链接，没有链接取编号。"""
    if path.suffix != ".csv":
        return path.read_text("utf-8").splitlines()
    with path.open(newline="", encoding="utf-8-sig") as f:
        return [row.get("链接") or row["编号"] for row in csv.DictReader(f)]


def dollars(text: str) -> Decimal:
    if not 0 < float(text) <= 1000:
        raise ValueError
    return Decimal(text)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("kind", choices=["search", "comments", "posts", "answers", "articles", "transcripts", "danmaku", "products", "reviews", "replays"])
    parser.add_argument("targets", nargs="+", help="平台（search、comments、posts、transcripts、reviews 要写），然后是词、链接、编号或 @文件名")
    parser.add_argument("--pages", type=int, default=1, help="每个词、每条内容最多取几页，默认 1")
    parser.add_argument("--comments", type=int, default=0, help="search 和 posts：每条内容再取几页评论，默认 0")
    parser.add_argument("--sort", help="search：按什么排，如 latest、popular，平台支持才有用")
    parser.add_argument("--filter", choices=["positive", "neutral", "negative", "with_media", "with_followups"], help="抖音商品评价只要哪一类")
    parser.add_argument("--budget", type=dollars, default=Decimal(1), help="这次最多花多少美元，默认 1，最多 1000")
    parser.add_argument("--out", default="export", help="文件名的开头，默认 export")
    parser.add_argument("--yes", action="store_true", help="确认调用（不加只报价）")
    args = parser.parse_args()
    kind, pages, out = args.kind, args.pages, args.out
    if pages < 1 or args.comments < 0:
        parser.error("--pages 至少是 1，--comments 不能是负数")

    by_platform = {"search": SEARCH, "comments": COMMENTS, "posts": POSTS, "reviews": REVIEWS, "transcripts": {"youtube": TRANSCRIPT}}.get(kind)
    platform, given = (args.targets[0], args.targets[1:]) if by_platform else ("", args.targets)
    if by_platform and (platform not in by_platform or not given):
        parser.error(f"{kind} 后面先写平台：{'、'.join(by_platform)}，再写词、链接或编号")
    if args.comments and (kind not in ("search", "posts") or platform not in WITH_COMMENTS):
        parser.error(f"--comments 用在 search 和 posts，支持：{'、'.join(sorted(WITH_COMMENTS))}")
    gone = [text for text in given if re.fullmatch(r"@.+(?:/.*|\.(?:txt|csv))", text) and not Path(text[1:]).is_file()]
    if gone:
        parser.error(f"没有这个文件：{'、'.join(text[1:] for text in gone)}（没有调用，没有扣费）")
    named = [line.strip() for text in given for line in (lines(Path(text[1:])) if text[0] == "@" and Path(text[1:]).is_file() else [text])]
    targets = list(dict.fromkeys(text for text in named if text))  # 重复的只取一次
    main_one = by_platform[platform] if by_platform else {"answers": "zhihu.questions.answers.list", "products": FOUND, "replays": REPLAYS, "danmaku": VIDEO}.get(kind)

    def ask(endpoint: str, text: str) -> dict:
        """一个目标写成接口的参数：链接、用户名还是编号。"""
        takes = contract(endpoint)["params"]
        if text.startswith("http"):
            if "url" in takes:
                return {"url": text}
            found = re.search(IN_LINK.get(platform, r"(?!)"), text)
            if not found:
                parser.error(f"这个接口只收编号，认不出这个链接里的编号：{text}")
            return {"id": found[1]}
        return {"username": text.lstrip("@")} if "username" in takes and ("id" not in takes or text[0] == "@") else {"id": text}

    # 每一步用哪个接口，大约几次、最多几次
    many = len(targets)
    size = lambda endpoint, which: contract(endpoint)["page"][which]
    if kind == "articles":
        zhihu = sum("zhihu.com" in text for text in targets)
        steps = [(ZHIHU, zhihu, zhihu), (WECHAT, many - zhihu, many - zhihu)]
    elif kind == "transcripts":
        channels = [text for text in targets if text[0] == "@" or re.fullmatch(r"UC[\w-]{22}", text)]
        listing, single = len(channels) * pages, many - len(channels)
        steps = [(POSTS["youtube"], listing, listing)] if listing else []
        steps += [(TRANSCRIPT, single + (listing and listing * size(POSTS["youtube"], "typical")), single + (listing and listing * size(POSTS["youtube"], "max")))]
    elif kind == "danmaku":
        steps = [(VIDEO, many, many), (DANMAKU, many, many)]
    elif kind == "replays":
        by_name = sum(not text.startswith("v2_") for text in targets)
        steps = [(REPLAYS, many, many), (ACCOUNTS, by_name, by_name)]
    else:
        steps = [(main_one, many * pages, many * pages)]
        follow, times = (DETAIL, 1) if kind == "products" else (COMMENTS[platform], args.comments) if args.comments else (None, 0)
        if follow:
            steps += [(follow, many * pages * times * size(main_one, "typical"), many * pages * times * size(main_one, "max"))]
    steps = [step for step in steps if step[2]]
    jobs = {} if kind in ("articles", "replays") else {text: {"query": text} if kind in ("search", "products") else ask(main_one, text) for text in targets if kind != "transcripts" or text not in channels}
    about, most = (sum(price(endpoint) * step[n] for endpoint, *step in steps) for n in (0, 1))
    print("，".join(f"{contract(endpoint)['name']['zh']} {'约 ' if low != high else ''}{low} 次 × ${price(endpoint).normalize():f}" for endpoint, low, high in steps))
    print(f"大约 ${about.normalize():f}，最多 ${most.normalize():f}；预算 ${args.budget}，到了就停。实际扣多少，跑完列出来。", flush=True)
    if not args.yes:
        print("加 --yes 真跑。")
        return
    need_key(SIGN_UP)
    job = Job(out, args.budget)

    try:
        if kind in ("search", "posts"):
            extra = {"sort": args.sort} if args.sort and "sort" in contract(main_one)["params"] else {}
            if kind == "search" and platform == "zhihu" and args.comments:
                extra["type"] = "answer"  # 评论接口按回答取
            items = [item for found in each(lambda text: job.fetch(main_one, {**jobs[text], **extra}, text, pages, "内容"), targets) for item in found]
            if args.comments:
                each(lambda i: job.fetch(COMMENTS[platform], {"id": i}, i, args.comments, "评论", {"post_id": i}), list(dict.fromkeys(item["id"] for item in items)))
        elif kind in ("comments", "answers", "reviews"):
            extra = {"filter": args.filter} if args.filter and "filter" in contract(main_one)["params"] else {}
            each(lambda text: job.fetch(main_one, {**jobs[text], **extra}, text, pages, {"comments": "评论", "answers": "回答", "reviews": "评价"}[kind]), targets)
        elif kind == "products":
            items = [item for found in each(lambda text: job.fetch(FOUND, jobs[text], text, pages, "搜索"), targets) for item in found]
            each(lambda i: job.fetch(DETAIL, {"id": i}, i, view="standard"), list(dict.fromkeys(item["id"] for item in items)))
        elif kind == "articles":
            each(lambda text: job.fetch(ZHIHU if "zhihu.com" in text else WECHAT, {"url": text}, text), targets)
        elif kind == "transcripts":
            videos = [item["id"] for text in channels for item in job.fetch(POSTS["youtube"], {"username": text[1:]} if text[0] == "@" else {"id": text}, text, pages, "视频")]
            each(lambda one: job.fetch(TRANSCRIPT, one[1], one[0]), [*jobs.items(), *((i, {"id": i}) for i in dict.fromkeys(videos) if i not in jobs)])
        elif kind == "danmaku":
            def danmaku(text: str) -> None:
                for video in job.fetch(VIDEO, jobs[text], text):
                    job.fetch(DANMAKU, {"cid": str(at(video, "ext.cid"))}, video.get("title") or text, 1, "弹幕", {"video": video["id"]})
            each(danmaku, targets)
        elif kind == "replays":
            def replays(text: str) -> None:
                account = text if text.startswith("v2_") else next((one["id"] for one in job.fetch(ACCOUNTS, {"query": text}, text) if one["name"] == text), None)
                if account:
                    job.fetch(REPLAYS, {"id": account}, text, 1, "直播回放")
                else:
                    job.problems.append(f"{text}：没找到名字一字不差的视频号")
            each(replays, targets)
    finally:
        wrote = [*write_tables(job, out), *write_files(job, out)]
        print("\n".join(wrote) or "没有取到数据")
        unsure = f"，其中 ${job.unsure.normalize():f} 没等到回答、按最高价算进来，扣没扣看控制台的用量" if job.unsure else ""
        print(f"这次扣费 ${job.spent.normalize():f}{unsure}")
    if job.over:
        print(f"预算 ${args.budget} 用完，还有 {job.over} 处没取。把 --budget 调大，用同一条命令再跑，只取剩下的。")
    if job.problems:
        print(f"{len(job.problems)} 处没取到，用同一条命令再跑会重试：", *job.problems[:5], *(["……"] if len(job.problems) > 5 else []), sep="\n  ")
    if job.over or job.problems:
        sys.exit(1)
    if kind == "posts" and platform == "wechat" and items:
        index, page_price = Path(f"{out}-内容.csv"), price(main_one)
        for account_id in targets:
            if not re.fullmatch(r"gh_[a-zA-Z0-9_]+", account_id):
                continue
            articles = [item for group in job.pages.values() for page in group
                        if page["what"] == account_id and page["endpoint"] == main_one for item in page["items"]]
            if not articles or any(not row.get("id") or not row.get("published_at") for row in articles):
                continue
            path = shlex.quote(str(index.resolve())) if os.name != "nt" else '"' + str(index.resolve()) + '"'
            print(f"下次只取新增文章目录：uvx social-media-monitor@1.1.1 only-new --from-export {path} {account_id} --yes")
            print(f"一个号每天查一次，每次一页，30 天约 ${30 * page_price}。没有新文章也查一页 ${page_price}，多翻一页另计 ${page_price}。")


if __name__ == "__main__":
    main()
