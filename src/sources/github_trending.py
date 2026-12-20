"""
GitHub 14 类日常开源软件选品雷达（A/B 班每日自动轮换）
面向普通用户：自动校验 Releases 成品安装包，过滤纯程序员开发库与高危项目
"""

import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models import NewsItem, SourceResult, SourceType
from sources.base import BaseSource
from translator import translate_to_chinese


class GitHubTrendingSource(BaseSource):
    """GitHub 消费级日常开源软件雷达（A/B 班每日轮换，兼容原接口）"""

    SEARCH_API_URL = "https://api.github.com/search/repositories"
    RELEASE_API_URL = "https://api.github.com/repos/{full_name}/releases/latest"

    # A 班（7 大品类）：偏移动日常、AI、美化、娱乐与生活习惯
    GROUP_A_CATEGORIES = [
        {
            "label": "📱 安卓APP",
            "queries": [
                "topic:android-app",
                "topic:foss-android",
            ],
            "min_stars": 200,
            "max_stars": 35000,
            "days": 120,
        },
        {
            "label": "🎵 听歌影音",
            "queries": [
                "(music OR podcast) player (android OR windows)",
                "(video OR audio) player (android OR windows)",
            ],
            "min_stars": 150,
            "max_stars": 35000,
            "days": 150,
        },
        {
            "label": "🤖 免费AI工具",
            "queries": [
                "(ai OR llm) (desktop OR chat) (windows OR android)",
                "(ocr OR whisper OR translate) (desktop OR windows)",
            ],
            "min_stars": 200,
            "max_stars": 40000,
            "days": 120,
        },
        {
            "label": "🎨 桌面美化壁纸",
            "queries": [
                "(wallpaper OR widget OR launcher) (windows OR android)",
                "(theme OR dock) (windows OR desktop)",
            ],
            "min_stars": 150,
            "max_stars": 35000,
            "days": 150,
        },
        {
            "label": "🎮 游戏模拟器",
            "queries": [
                "(emulator OR retro) (android OR windows)",
                "topic:game (android OR windows)",
            ],
            "min_stars": 200,
            "max_stars": 35000,
            "days": 150,
        },
        {
            "label": "📂 文件互传清理",
            "queries": [
                "(file-transfer OR share OR cleaner) (android OR windows)",
                "(disk OR duplicate OR sync) (windows OR android)",
            ],
            "min_stars": 150,
            "max_stars": 35000,
            "days": 150,
        },
        {
            "label": "⏰ 习惯与健康",
            "queries": [
                "(habit OR pomodoro OR timer) (android OR windows)",
                "(fitness OR calorie OR workout) (android OR flutter)",
            ],
            "min_stars": 80,
            "max_stars": 30000,
            "days": 180,
        },
    ]

    # B 班（7 大品类）：偏电脑办公、阅读、记账、图文处理、学习与隐私安全
    GROUP_B_CATEGORIES = [
        {
            "label": "💻 Windows软件",
            "queries": [
                "topic:windows-app",
                "topic:desktop-app",
            ],
            "min_stars": 200,
            "max_stars": 35000,
            "days": 120,
        },
        {
            "label": "📖 阅读电子书",
            "queries": [
                "(ebook OR epub OR manga) reader",
                "(rss OR news) reader (android OR windows)",
            ],
            "min_stars": 150,
            "max_stars": 35000,
            "days": 150,
        },
        {
            "label": "💰 记账财务",
            "queries": [
                "(expense OR budget) (android OR flutter)",
                "(finance OR accounting) (android OR windows)",
            ],
            "min_stars": 80,
            "max_stars": 30000,
            "days": 180,
        },
        {
            "label": "⚡ 效率工具",
            "queries": [
                "(note OR markdown OR todo) (android OR windows)",
                "(clipboard OR screenshot OR downloader) (windows OR android)",
            ],
            "min_stars": 250,
            "max_stars": 35000,
            "days": 120,
        },
        {
            "label": "🖼️ 图片视频处理",
            "queries": [
                "(video-editor OR screen-recorder OR converter) (windows OR desktop)",
                "(image OR photo) (editor OR compress) (windows OR android)",
            ],
            "min_stars": 150,
            "max_stars": 35000,
            "days": 150,
        },
        {
            "label": "📄 PDF与学习",
            "queries": [
                "(pdf OR mindmap) (windows OR android)",
                "(flashcard OR dictionary OR study) (android OR windows)",
            ],
            "min_stars": 120,
            "max_stars": 35000,
            "days": 150,
        },
        {
            "label": "🔐 密码与隐私",
            "queries": [
                "(password-manager OR authenticator OR totp) (android OR windows)",
                "(adblock OR privacy) (android OR windows)",
            ],
            "min_stars": 150,
            "max_stars": 35000,
            "days": 150,
        },
    ]

    # 过滤纯程序员开发库与合规高危关键词（保留支持插件的优质桌面工具）
    BLACKLIST_PATTERNS = [
        r"\bsdk\b",
        r"\bframework\b",
        r"\blibrary\b",
        r"\bboilerplate\b",
        r"\btemplate\b",
        r"\bcompiler\b",
        r"\bkernel\b",
        r"\bdriver\b",
        r"\bkubernetes\b",
        r"\bterraform\b",
        r"\bansible\b",
        r"\bcli\b",
        r"command[\s-]line",
        r"\bmcp\b",
        r"\bawesome-",
        r"\binterview\b",
        r"\bleetcode\b",
        r"\btutorial\b",
        r"\bcourse\b",
        r"\bvscode\b",
        r"\bneovim\b",
        r"\bemacs\b",
        r"\bwebpack\b",
        r"\bcrack\b",
        r"\bkeygen\b",
        r"\bpatcher\b",
        r"\bbypass\b",
        r"\bexploit\b",
        r"\bpentest\b",
        r"\bcheat\b",
        r"\bnsfw\b",
        r"\bhentai\b",
    ]

    # 忽略的校验文件与非面向普通用户的打包后缀
    IGNORE_ASSET_EXTS = (
        ".sha256", ".sha512", ".sha1", ".md5", ".sig", ".asc",
        ".txt", ".json", ".yml", ".yaml", ".blockmap", ".zsync",
        ".deb", ".rpm", ".tar.gz", ".tar.xz", ".pdb",
    )

    def __init__(self):
        self.token = (os.environ.get("GITHUB_TOKEN") or "").strip()
        self.session = requests.Session()
        self.session.headers.update({
            "Accept": "application/vnd.github+json",
            "User-Agent": "TechDigest-ConsumerAppRadar/2.0",
        })
        if self.token:
            self.session.headers["Authorization"] = f"Bearer {self.token}"

        self._blacklist_regex = re.compile(
            "|".join(self.BLACKLIST_PATTERNS),
            re.IGNORECASE
        )

    @property
    def source_type(self) -> SourceType:
        return SourceType.GITHUB

    @property
    def display_name(self) -> str:
        return "GitHub 日常开源软件"

    @property
    def icon(self) -> str:
        return "📦"

    @property
    def color(self) -> str:
        return "#24292e"

    @property
    def gradient(self) -> str:
        return "linear-gradient(135deg, #667eea 0%, #764ba2 100%)"

    def fetch(self, limit: int = 20, language: str = "", since: str = "daily") -> SourceResult:
        """
        按北京时间执行 A/B 班每日轮换，每班抓取 7 大日常品类并严格校验存在成品安装包
        """
        try:
            enable_dedup = os.environ.get("ENABLE_HISTORY_DEDUP", "true").lower() == "true"
            sent_ids = self._load_sent_ids() if enable_dedup else set()

            # 统一使用北京时间（UTC+8），保证早 6:37 自动运行与白天手动测试处于同一班次
            bj_tz = timezone(timedelta(hours=8))
            bj_now = datetime.now(bj_tz)
            day_of_year = bj_now.timetuple().tm_yday

            if day_of_year % 2 == 1:
                today_group = "A班"
                categories = self.GROUP_A_CATEGORIES
            else:
                today_group = "B班"
                categories = self.GROUP_B_CATEGORIES

            # 同一班次每隔 2 天自动切换细分查询词顺序
            cycle_index = day_of_year // 2

            print(f"  🗓️ 今日执行【{today_group}】轮换（共 {len(categories)} 个品类）")

            items: list[NewsItem] = []
            seen_urls: set[str] = set()
            release_checks = 0
            max_release_checks = 90 if self.token else 25

            per_category_quota = max(2, (limit + len(categories) - 1) // len(categories))

            for cat in categories:
                if len(items) >= limit or release_checks >= max_release_checks:
                    break

                cat_label = cat["label"]
                queries = cat["queries"]
                ordered_queries = queries[cycle_index % len(queries):] + queries[:cycle_index % len(queries)]
                since_date = (bj_now - timedelta(days=cat["days"])).strftime("%Y-%m-%d")

                cat_found = 0
                for raw_q in ordered_queries:
                    if cat_found >= per_category_quota or len(items) >= limit or release_checks >= max_release_checks:
                        break

                    full_query = (
                        f"{raw_q} stars:{cat['min_stars']}..{cat['max_stars']} "
                        f"pushed:>={since_date} archived:false fork:false"
                    )

                    # 最多翻 2 页，自动跳过已发过的历史软件
                    for page in (1, 2):
                        if cat_found >= per_category_quota or len(items) >= limit or release_checks >= max_release_checks:
                            break

                        repos = self._search_repos(full_query, page=page, per_page=25)
                        # 控制 Search API 请求频率（上限 30 次/分钟），彻底避免限流
                        time.sleep(2.1)

                        if not repos:
                            break

                        for repo in repos:
                            if cat_found >= per_category_quota or len(items) >= limit or release_checks >= max_release_checks:
                                break

                            url = repo.get("html_url", "")
                            if not url or url in seen_urls:
                                continue

                            uid = hashlib.md5(url.encode()).hexdigest()[:16]
                            if uid in sent_ids:
                                continue

                            if self._is_noise_or_risky(repo):
                                continue

                            release_checks += 1
                            release_info = self._check_installers(repo.get("full_name", ""))
                            if not release_info:
                                continue

                            seen_urls.add(url)
                            item = self._build_news_item(
                                repo=repo,
                                category_label=cat_label,
                                release_info=release_info,
                                rank=len(items) + 1,
                            )
                            items.append(item)
                            cat_found += 1

            # 按星标重新排序并重编号
            items.sort(key=lambda x: x.score or 0, reverse=True)
            for idx, item in enumerate(items, 1):
                item.rank = idx

            print(
                f"  📦 【{today_group}】雷达完成：校验 {release_checks} 个候选仓库，"
                f"精选出 {len(items)} 个带安装包软件"
            )
            return self._create_success_result(items)

        except Exception as e:
            return self._create_error_result(str(e))

    def _load_sent_ids(self) -> set[str]:
        """提前读取历史去重文件，避免重复检查已发过的仓库"""
        try:
            root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            history_path = os.path.join(root_dir, "data", "history.json")
            if os.path.exists(history_path):
                with open(history_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return set(data.get("sent_items", {}).keys())
        except Exception as e:
            print(f"  ⚠️ 读取历史记录失败（忽略继续）: {e}")
        return set()

    def _search_repos(self, query: str, page: int = 1, per_page: int = 25) -> list[dict]:
        """调用 GitHub Search API 搜索仓库"""
        params = {
            "q": query,
            "sort": "stars",
            "order": "desc",
            "per_page": per_page,
            "page": page,
        }
        try:
            resp = self.session.get(self.SEARCH_API_URL, params=params, timeout=20)
            if resp.status_code == 403:
                print("  ⚠️ GitHub Search API 触发限流，稍后自动跳过当前分页")
                return []
            if resp.status_code != 200:
                print(f"  ⚠️ 搜索请求失败 ({resp.status_code}): {query}")
                return []
            return resp.json().get("items", [])
        except Exception as e:
            print(f"  ⚠️ 搜索异常: {e}")
            return []

    def _is_noise_or_risky(self, repo: dict) -> bool:
        """过滤纯开发工具、无简介仓库和违规项目"""
        desc = (repo.get("description") or "").strip()
        if not desc or len(desc) < 10:
            return True

        full_name = repo.get("full_name") or ""
        topics = " ".join(repo.get("topics") or [])
        text = f"{full_name} {desc} {topics}"

        if self._blacklist_regex.search(text):
            return True

        return False

    def _check_installers(self, full_name: str) -> Optional[dict]:
        """检查仓库最新 Release 是否包含普通人可直接使用的安装包"""
        if not full_name:
            return None

        url = self.RELEASE_API_URL.format(full_name=full_name)
        try:
            resp = self.session.get(url, timeout=12)
            if resp.status_code != 200:
                return None

            data = resp.json()
            assets = data.get("assets") or []
            if not assets:
                return None

            platforms: list[str] = []
            sample_files: list[str] = []

            for asset in assets:
                name = asset.get("name") or ""
                lower = name.lower()

                if not name or lower.endswith(self.IGNORE_ASSET_EXTS):
                    continue

                matched_platform = None
                if lower.endswith(".apk"):
                    matched_platform = "安卓APK"
                elif lower.endswith((".exe", ".msi", ".msix")):
                    matched_platform = "Windows安装包"
                elif lower.endswith(".dmg"):
                    matched_platform = "Mac安装包"
                elif lower.endswith(".appimage"):
                    matched_platform = "Linux桌面版"
                elif lower.endswith((".zip", ".7z")) and any(
                    k in lower for k in ("win64", "win-x64", "windows", "win_x64", "portable")
                ):
                    matched_platform = "Windows绿色版"

                if matched_platform:
                    if matched_platform not in platforms:
                        platforms.append(matched_platform)
                    if len(sample_files) < 2:
                        sample_files.append(name)

            if not platforms:
                return None

            return {
                "tag": data.get("tag_name") or "",
                "platforms": platforms,
                "sample_files": sample_files,
            }
        except Exception:
            return None

    def _build_news_item(
        self,
        repo: dict,
        category_label: str,
        release_info: dict,
        rank: int,
    ) -> NewsItem:
        """组装为标准 NewsItem，与邮件模板和 AI 选品无缝兼容"""
        full_name = repo.get("full_name", "")
        title = full_name.replace("/", " / ").strip()
        url = repo.get("html_url", f"https://github.com/{full_name}")
        raw_desc = (repo.get("description") or "").strip()

        try:
            desc_cn = translate_to_chinese(raw_desc) if raw_desc else ""
        except Exception:
            desc_cn = raw_desc

        platforms_str = " / ".join(release_info["platforms"])
        files_str = ", ".join(release_info["sample_files"])
        tag_str = release_info.get("tag", "")
        version_part = f" {tag_str}" if tag_str else ""

        enriched_desc_cn = (
            f"【{category_label} | {platforms_str}{version_part}】{desc_cn}"
            f"（安装包示例：{files_str}）"
        )

        stars = int(repo.get("stargazers_count") or 0)
        forks = int(repo.get("forks_count") or 0)
        language = repo.get("language") or ""
        og_image = f"https://opengraph.githubassets.com/1/{full_name}"

        tech_tags = [category_label] + release_info["platforms"]
        if language:
            tech_tags.append(language)

        return NewsItem(
            source=self.source_type,
            title=title,
            url=url,
            description=f"[{category_label} | {platforms_str}] {raw_desc} (Assets: {files_str})",
            description_cn=enriched_desc_cn,
            image_url=og_image,
            score=stars,
            rank=rank,
            tech_stack=tech_tags,
            extra={
                "language": language,
                "stars": str(stars),
                "forks": str(forks),
                "stars_today": "",
                "category": category_label,
                "platforms": platforms_str,
                "sample_files": files_str,
            },
        )


if __name__ == "__main__":
    source = GitHubTrendingSource()
    result = source.fetch(limit=10)
    if result.success:
        print(f"共获取 {result.count} 个日常开源软件：")
        for item in result.items:
            print(f"#{item.rank} {item.title} (⭐ {item.score})")
            print(f"  {item.description_cn}")
            print(f"  {item.url}\n")
    else:
        print(f"获取失败: {result.error_message}")
