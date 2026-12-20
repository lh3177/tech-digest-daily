"""
AI 公众号与微信贴图选品生成器
从多源技术资讯中筛出适合面向普通数码爱好者分享的免费/开源工具
"""

import json
from typing import Optional
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models import NewsItem, SourceResult, AISummary, UserProfile, SourceType
from ai.llm_client import LLMClient
from ai.github_profile import GitHubProfileFetcher


class AISummarizer:
    """AI 选品分析器"""

    def __init__(self, llm_client: Optional[LLMClient] = None):
        self.llm_client = llm_client or LLMClient()

    def generate_summary(
        self,
        results: list[SourceResult],
        user_profile: Optional[UserProfile] = None
    ) -> AISummary:
        prompt = self._build_prompt(results, user_profile)

        try:
            response = self.llm_client.chat_json(prompt, temperature=0.4)
            return AISummary.from_dict(response)
        except Exception as e:
            print(f"AI 选品生成失败: {e}")
            return AISummary(
                summary="今日开源与产品资讯已整理完毕，请查看下方原始列表挑选测试。",
                recommendations=[]
            )

    def _build_prompt(
        self,
        results: list[SourceResult],
        user_profile: Optional[UserProfile] = None
    ) -> str:
        """构建公众号选品专用 Prompt"""

        content_sections = []
        for result in results:
            if result.success and result.items:
                section = self._format_source_items_with_score(result)
                content_sections.append(section)

        content_section = "\n\n".join(content_sections)

        prompt = f"""你是一位面向普通数码爱好者、学生与职场人（非程序员）的微信公众号及微信贴图（小绿书）选品编辑。
下面是我今天从 GitHub、Product Hunt、Hacker News、Dev.to 抓取到的原始项目和资讯列表。请你严格按以下规则过滤、打分，挑出真正适合做公众号分享和网盘拉新的宝藏工具。

## 今日原始候选池

{content_section}

---

## 选品硬规则（请严格执行）

### 一、强制淘汰（满足任意一条直接丢弃，绝不推荐）
1. **纯程序员向内容**：编程语言框架、SDK、底层算法库、后端运维工具、编程教程、开发圈八卦或纯行业新闻。
2. **安装门槛过高**：GitHub 项目必须自己配 Python/Node/Docker 环境，或只有命令行（CLI）没有图形界面的，一律淘汰。
3. **纯付费海外工具**：Product Hunt 上无免费版、必须绑海外信用卡才能试用的高价 SaaS，一律淘汰。
4. **合规高危红线**：涉及商业软件破解补丁、绕过付费墙、违规爬虫、或内置侵权影视/音乐资源的项目，一律淘汰。

### 二、高优先级保留（满足越多越排前）
1. **强替代刚需**：能免费/开源替代收费贵、广告多的主流软件（例如：听歌、电子书阅读、本地记账、影音处理、文件传输、PDF/OCR、轻量 AI 效率工具、好玩的小众实用 APP）。
2. **开箱即用**：有现成 Windows/Mac/Android 安装包、浏览器插件，或打开就能用的免费网页工具。
3. **视觉与拉新潜力**：界面直观干净，适合截 3-5 张实测图发微信贴图，且普通读者有强烈意愿回复关键词领取安装包或体验链接。

---

## 你的输出任务

### 1. summary（150-220字）
用简洁直白的中文写一段“今日选品结论”，包含：
- 今天候选池整体质量如何（例如：是否出了值得优先实测的爆款软件，还是大多为纯开发噪音）；
- 优先推荐马上实测的 1-2 个方向；
- 简短提醒今天适合发“微信贴图”还是“公众号合集”。

### 2. recommendations（精选 TOP 5，宁缺毋滥）
只保留真正符合上述标准的项目（最多 5 个；如果今天合格的不足 5 个就如实输出 1-3 个，绝不要拿纯开发库凑数）。
每条包含以下字段：
- **title**: 项目/产品名称
- **source**: 来源平台（GitHub / Product Hunt / Hacker News / Dev.to）
- **url**: 必须原样保留下方提供的原始 URL
- **highlight**: 载体与标签，只能从以下选 1 个最贴切的：
  "📱 适合微信贴图"、"📝 适合公众号短文"、"🔥 高潜爆款"、"🎁 网盘拉新潜力"、"🌐 免费网页神器"
- **reason**: 用紧凑的 1 段中文写清 4 个要素（总计 90-140 字）：
  【定位】替代哪款收费/广告软件 + 普通人最爽的 1 个卖点；【门槛】开箱即用还是需简单配置；【劝退点】如实写 1 个潜在缺点（如纯英文/仅限电脑端/需网络环境）；【参考标题】给 1 个适合微信贴图首图的大字标题。

### 输出格式
请直接输出合法的纯 JSON 对象，不要包含任何 Markdown 代码块标记或多余解释，结构如下：

{{
  "summary": "今日选品结论...",
  "recommendations": [
    {{
      "title": "项目名称",
      "source": "GitHub",
      "url": "https://...",
      "reason": "【定位】...【门槛】...【劝退点】...【参考标题】...",
      "highlight": "📱 适合微信贴图"
    }}
  ]
}}
"""
        return prompt

    def _format_source_items_with_score(self, result: SourceResult) -> str:
        """格式化单个数据源的内容"""
        source_names = {
            SourceType.GITHUB: "GitHub Trending",
            SourceType.HACKERNEWS: "Hacker News",
            SourceType.PRODUCTHUNT: "Product Hunt",
            SourceType.DEVTO: "Dev.to"
        }

        name = source_names.get(result.source, str(result.source))
        lines = [f"### {name} ({len(result.items)} 条)"]

        for i, item in enumerate(result.items[:20], 1):
            title = item.title
            desc = item.description_cn or item.description
            desc = desc[:160] + "..." if len(desc) > 160 else desc
            url = item.url

            score_str = ""
            if item.score:
                if result.source == SourceType.GITHUB:
                    stars_today = item.extra.get("stars_today", "")
                    score_str = f"⭐ {item.score}"
                    if stars_today:
                        score_str += f" (今日 +{stars_today})"
                elif result.source == SourceType.HACKERNEWS:
                    score_str = f"🔺 {item.score} points"
                elif result.source == SourceType.PRODUCTHUNT:
                    score_str = f"⬆️ {item.score} votes"
                elif result.source == SourceType.DEVTO:
                    score_str = f"❤️ {item.score} reactions"

            depth_info = ""
            if item.readme_summary:
                depth_info += f"\n   📖 README: {item.readme_summary[:180]}..."
            if item.tech_stack:
                depth_info += f"\n   🛠️ 技术栈: {', '.join(item.tech_stack[:5])}"

            lines.append(f"{i}. **{title}** {score_str}")
            lines.append(f"   {desc}")
            lines.append(f"   链接: {url}")
            if depth_info:
                lines.append(depth_info)

        return "\n".join(lines)


def generate_ai_summary(
    results: list[SourceResult],
    username: Optional[str] = None,
    llm_api_key: Optional[str] = None,
    github_token: Optional[str] = None
) -> AISummary:
    """便捷函数：生成 AI 选品总结"""
    llm_client = LLMClient(api_key=llm_api_key)

    user_profile = None
    if username:
        try:
            fetcher = GitHubProfileFetcher(token=github_token)
            user_profile = fetcher.get_user_profile(username)
        except Exception as e:
            print(f"  ⚠️ 获取用户偏好失败: {e}")

    summarizer = AISummarizer(llm_client)
    return summarizer.generate_summary(results, user_profile)
