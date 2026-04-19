"""
RSS 每日早报生成器
- 抓取汽车 & AI 行业 RSS 源
- 规则过滤低价值内容
- Kimi API (OpenAI 兼容) 提炼总结
- 输出：
    1) src/content/briefs/<date>.md   → Astro 站点（GitHub Pages）
    2) output/brief_<date>.html       → 公众号粘贴用
    3) 推送到微信公众号草稿箱（可选）
"""

import os
import json
import hashlib
import sqlite3
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import feedparser
import requests
import yaml
from jinja2 import Template

# ============================================================
# 配置
# ============================================================

API_KEY = os.environ.get("API_KEY", "")
API_BASE_URL = os.environ.get("API_BASE_URL", "https://api.moonshot.cn/v1")
API_MODEL = os.environ.get("API_MODEL", "kimi-k2.5")

WECHAT_APPID = os.environ.get("WECHAT_APPID", "")
WECHAT_SECRET = os.environ.get("WECHAT_SECRET", "")

ROOT = Path(__file__).parent
DB_PATH = ROOT / "history.db"
SITE_CONTENT_DIR = ROOT / "src" / "content" / "briefs"
OUTPUT_DIR = ROOT / "output"

FETCH_HOURS = 26

# ============================================================
# RSS 源配置
# ============================================================

RSS_SOURCES = {
    "汽车行业": [
        {
            "name": "36氪",
            "url": "https://36kr.com/feed",
            "keywords_filter": ["汽车", "造车", "新能源", "电动", "智驾", "自动驾驶",
                                "特斯拉", "比亚迪", "蔚来", "小鹏", "理想", "问界",
                                "充电", "电池", "车企"],
        },
        {
            "name": "CnEVPost",
            "url": "https://cnevpost.com/feed/",
            "keywords_filter": [],
        },
        {
            "name": "Electrek",
            "url": "https://electrek.co/feed/",
            "keywords_filter": [],
        },
        {
            "name": "TechCrunch Transportation",
            "url": "https://techcrunch.com/category/transportation/feed/",
            "keywords_filter": [],
        },
    ],
    "AI行业": [
        {
            "name": "36氪",
            "url": "https://36kr.com/feed",
            "keywords_filter": ["AI", "人工智能", "大模型", "GPT", "Claude", "LLM",
                                "机器学习", "深度学习", "AIGC", "智能体", "Agent"],
        },
        {
            "name": "The Verge AI",
            "url": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
            "keywords_filter": [],
        },
        {
            "name": "Hacker News AI",
            "url": "https://hnrss.org/newest?q=AI+LLM",
            "keywords_filter": [],
        },
    ],
}

BLACKLIST_KEYWORDS = [
    "优惠", "促销", "折扣", "领券", "返现", "抽奖", "福利",
    "合作推广", "广告", "赞助", "sponsored", "promotion",
    "排行榜", "盘点", "你不知道的",
]
MIN_CONTENT_LENGTH = 80


# ============================================================
# 数据库：去重
# ============================================================

def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS seen_articles (
            url_hash TEXT PRIMARY KEY,
            url TEXT,
            title TEXT,
            seen_at TEXT
        )
    """)
    conn.commit()
    return conn


def is_seen(conn, url):
    url_hash = hashlib.md5(url.encode()).hexdigest()
    return conn.execute(
        "SELECT 1 FROM seen_articles WHERE url_hash = ?", (url_hash,)
    ).fetchone() is not None


def mark_seen(conn, url, title):
    url_hash = hashlib.md5(url.encode()).hexdigest()
    conn.execute(
        "INSERT OR IGNORE INTO seen_articles (url_hash, url, title, seen_at) VALUES (?, ?, ?, ?)",
        (url_hash, url, title, datetime.now(timezone.utc).isoformat()),
    )
    conn.commit()


def cleanup_old(conn, days=30):
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    conn.execute("DELETE FROM seen_articles WHERE seen_at < ?", (cutoff,))
    conn.commit()


# ============================================================
# RSS 抓取 & 过滤
# ============================================================

def is_low_value(title, summary):
    text = (title + " " + summary).lower()
    for kw in BLACKLIST_KEYWORDS:
        if kw.lower() in text:
            return True
    return len(summary.strip()) < MIN_CONTENT_LENGTH


def matches_keywords(title, summary, keywords):
    if not keywords:
        return True
    text = (title + " " + summary).lower()
    return any(kw.lower() in text for kw in keywords)


def fetch_rss_articles(category, sources, conn):
    cutoff_time = datetime.now(timezone.utc) - timedelta(hours=FETCH_HOURS)
    articles = []

    for source in sources:
        print(f"  📡 抓取 {source['name']}: {source['url']}")
        try:
            feed = feedparser.parse(source["url"])
        except Exception as e:
            print(f"    ❌ 抓取失败: {e}")
            continue

        for entry in feed.entries:
            published = None
            if hasattr(entry, "published_parsed") and entry.published_parsed:
                published = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
            elif hasattr(entry, "updated_parsed") and entry.updated_parsed:
                published = datetime(*entry.updated_parsed[:6], tzinfo=timezone.utc)

            if published and published < cutoff_time:
                continue

            title = entry.get("title", "").strip()
            link = entry.get("link", "").strip()
            summary = entry.get("summary", entry.get("description", "")).strip()
            summary = re.sub(r"<[^>]+>", "", summary).strip()

            if not title or not link:
                continue
            if is_seen(conn, link):
                continue
            if not matches_keywords(title, summary, source.get("keywords_filter", [])):
                continue
            if is_low_value(title, summary):
                print(f"    🗑️ 过滤低价值: {title[:40]}...")
                continue

            articles.append({
                "source": source["name"],
                "title": title,
                "url": link,
                "summary": summary[:200],
                "published": published.isoformat() if published else "",
            })
            mark_seen(conn, link, title)

    print(f"  ✅ {category}: 获取 {len(articles)} 篇有效文章")
    return articles


# ============================================================
# AI API 调用
# ============================================================

PROMPT_TEMPLATE = """你是一位资深行业分析师，请基于以下新闻素材生成今日早报，并按结构化 JSON 输出。

要求：
1. 整体覆盖「汽车行业」与「AI行业」两个分类
2. 在 `categories` 中按分类整理 3-5 条最有价值资讯，每条提供：headline、comment（1-2 句点评）、url、source、importance（1-5）
3. 每个分类给一句 observation 总结
4. 在 `highlights` 中跨分类挑选 3-6 条最值得关注的新闻（importance ≥ 4），每条包含：title、summary（一两句）、url、source、category、importance
5. 在 `industry_events` 中提炼 0-4 条具备行业里程碑意义的事件（融资、政策、新车发布、模型发布等），每条包含：title、description、url、category，以及（可选）date
6. `tags` 给出 5-12 个能代表今日话题的关键词（中文/英文均可）
7. `greeting` 一句开场白
8. 去掉重复、软文、水文；语气专业自然

仅返回 JSON，不要 markdown 代码块、不要任何解释。结构示例：
{{"greeting":"...","tags":["..."],"highlights":[{{"title":"...","summary":"...","url":"...","source":"...","category":"汽车","importance":4}}],"categories":{{"汽车":{{"items":[{{"headline":"...","comment":"...","url":"...","source":"...","importance":3}}],"observation":"..."}},"AI":{{"items":[],"observation":"..."}}}},"industry_events":[{{"title":"...","description":"...","url":"...","category":"AI","date":"2026-04-19"}}]}}

今日素材：

【汽车行业】
{auto_articles}

【AI行业】
{ai_articles}
"""


def format_articles_for_prompt(articles):
    if not articles:
        return "（今日暂无相关资讯）"
    lines = []
    for i, a in enumerate(articles, 1):
        lines.append(f"[{i}] {a['title']} | {a['source']} | {a['url']}")
        lines.append(f"    {a['summary']}")
        lines.append("")
    return "\n".join(lines)


def call_ai_api(auto_articles, ai_articles):
    """调用 AI API 生成早报（兼容 OpenAI 格式）"""
    prompt = PROMPT_TEMPLATE.format(
        auto_articles=format_articles_for_prompt(auto_articles),
        ai_articles=format_articles_for_prompt(ai_articles),
    )

    print("🤖 调用 Kimi API...")
    response = requests.post(
        f"{API_BASE_URL}/chat/completions",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {API_KEY}",
        },
        json={
            "model": API_MODEL,
            "max_tokens": 32000,
            "messages": [{"role": "user", "content": prompt}],
        },
        timeout=300,
    )
    response.raise_for_status()
    data = response.json()

    text = data["choices"][0]["message"]["content"]
    print(f"📋 AI 返回长度: {len(text)} 字符")

    text = text.strip()
    text = re.sub(r"^```json\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    json_match = re.search(r'\{[\s\S]*\}', text)
    if json_match:
        text = json_match.group()

    try:
        result = json.loads(text)
    except json.JSONDecodeError as e:
        print(f"⚠️ JSON 解析失败: {e}")
        fixed = re.sub(r',\s*([}\]])', r'\1', text)
        try:
            result = json.loads(fixed)
            print("✅ 修复后解析成功")
        except json.JSONDecodeError:
            print("❌ 仍然失败，使用空结构")
            result = {
                "greeting": "今日早报生成异常，请检查日志",
                "tags": [],
                "highlights": [],
                "categories": {},
                "industry_events": [],
            }

    return normalize_brief(result)


def normalize_brief(raw):
    """容错化：补齐缺失字段、清理类型，方便下游写 frontmatter。"""
    out = {
        "greeting": str(raw.get("greeting", "")).strip(),
        "tags": [str(t).strip() for t in (raw.get("tags") or []) if str(t).strip()],
        "highlights": [],
        "categories": {},
        "industry_events": [],
    }

    for h in raw.get("highlights") or []:
        if not isinstance(h, dict) or not h.get("title") or not h.get("url"):
            continue
        out["highlights"].append({
            "title": str(h.get("title", "")).strip(),
            "summary": str(h.get("summary", "")).strip(),
            "url": str(h.get("url", "")).strip(),
            "source": str(h.get("source", "")).strip(),
            "category": str(h.get("category", "")).strip(),
            "importance": clamp_int(h.get("importance"), 1, 5, 4),
        })

    cats_raw = raw.get("categories")
    if isinstance(cats_raw, dict):
        for cat, block in cats_raw.items():
            if not isinstance(block, dict):
                continue
            items = []
            for it in block.get("items") or []:
                if not isinstance(it, dict) or not it.get("headline") or not it.get("url"):
                    continue
                items.append({
                    "headline": str(it.get("headline", "")).strip(),
                    "comment": str(it.get("comment", "")).strip(),
                    "url": str(it.get("url", "")).strip(),
                    "source": str(it.get("source", "")).strip(),
                    "importance": clamp_int(it.get("importance"), 1, 5, 3),
                })
            out["categories"][str(cat)] = {
                "items": items,
                "observation": str(block.get("observation", "")).strip(),
            }
    elif isinstance(raw.get("auto_sections"), list):
        # 兼容旧 prompt 输出（auto_sections）
        for sec in raw["auto_sections"]:
            if not isinstance(sec, dict):
                continue
            cat = str(sec.get("title", "其它")).strip() or "其它"
            items = []
            for it in sec.get("items") or []:
                if not isinstance(it, dict):
                    continue
                items.append({
                    "headline": str(it.get("headline", "")).strip(),
                    "comment": str(it.get("comment", "")).strip(),
                    "url": str(it.get("url", "")).strip(),
                    "source": str(it.get("source", "")).strip(),
                    "importance": clamp_int(it.get("importance"), 1, 5, 3),
                })
            out["categories"][cat] = {
                "items": items,
                "observation": str(sec.get("observation", "")).strip(),
            }

    for e in raw.get("industry_events") or []:
        if not isinstance(e, dict) or not e.get("title"):
            continue
        out["industry_events"].append({
            "title": str(e.get("title", "")).strip(),
            "description": str(e.get("description", "")).strip(),
            "url": str(e.get("url", "")).strip(),
            "category": str(e.get("category", "")).strip(),
            "date": str(e.get("date", "")).strip(),
        })

    print(f"✅ 解析完成：{len(out['highlights'])} 亮点 / "
          f"{sum(len(v['items']) for v in out['categories'].values())} 分类资讯 / "
          f"{len(out['industry_events'])} 行业大事")
    return out


def clamp_int(v, lo, hi, default):
    try:
        n = int(v)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, n))


# ============================================================
# 写入 Astro 站点 (Markdown + frontmatter)
# ============================================================

def write_brief_markdown(brief_data, today_str, article_count):
    SITE_CONTENT_DIR.mkdir(parents=True, exist_ok=True)
    md_path = SITE_CONTENT_DIR / f"{today_str}.md"

    frontmatter = {
        "date": today_str,
        "title": f"每日早报 · {today_str} · 汽车 & AI",
        "greeting": brief_data.get("greeting", ""),
        "highlights": brief_data.get("highlights", []),
        "categories": brief_data.get("categories", {}),
        "industry_events": brief_data.get("industry_events", []),
        "tags": brief_data.get("tags", []),
        "article_count": article_count,
    }

    yaml_block = yaml.safe_dump(
        frontmatter, allow_unicode=True, sort_keys=False, default_flow_style=False
    )
    md = f"---\n{yaml_block}---\n"
    md_path.write_text(md, encoding="utf-8")
    print(f"📝 已写入站点 Markdown: {md_path.relative_to(ROOT)}")
    return md_path


# ============================================================
# 公众号 HTML（保留旧能力）
# ============================================================

WECHAT_HTML_TEMPLATE = """<div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; color: #333; line-height: 1.8; padding: 10px;">
<div style="text-align: center; margin-bottom: 24px;">
<h1 style="font-size: 22px; font-weight: 700; color: #1a1a1a; margin: 0;">📰 每日早报</h1>
<p style="font-size: 13px; color: #999; margin-top: 6px;">{{ greeting }}</p>
<div style="width: 40px; height: 3px; background: linear-gradient(90deg, #FF6B35, #4ECDC4); margin: 12px auto 0;"></div>
</div>
{% for cat, block in categories.items() %}
<div style="margin-bottom: 28px;">
<h2 style="font-size: 18px; font-weight: 700; color: #1a1a1a; margin: 0 0 16px 0; padding-bottom: 8px; border-bottom: 2px solid #FF6B35;">{{ cat }}</h2>
{% for item in block.items %}
<div style="margin-bottom: 20px; padding: 14px 16px; background: #f9f9f9; border-radius: 8px; border-left: 3px solid #FF6B35;">
<div style="font-size: 15px; font-weight: 600; color: #1a1a1a; margin-bottom: 6px;">📌 {{ item.headline }}</div>
<div style="font-size: 14px; color: #555; line-height: 1.7;">💡 {{ item.comment }}</div>
<div style="margin-top: 8px;"><a href="{{ item.url }}" style="font-size: 12px; color: #1e80ff; text-decoration: none;">🔗 阅读原文 →</a></div>
</div>
{% endfor %}
{% if block.observation %}
<div style="padding: 10px 14px; background: #FFF5F0; border-radius: 6px; font-size: 13px; color: #666;">📊 <strong>今日观察：</strong>{{ block.observation }}</div>
{% endif %}
</div>
{% endfor %}
<div style="text-align: center; padding: 16px 0; border-top: 1px solid #eee; margin-top: 20px;">
<p style="font-size: 12px; color: #bbb; margin: 0;">由 RSS + AI 自动生成 · 每日早 7:00 更新</p>
</div>
</div>"""


def render_wechat_html(brief_data):
    template = Template(WECHAT_HTML_TEMPLATE)
    return template.render(
        greeting=brief_data.get("greeting", ""),
        categories=brief_data.get("categories", {}),
    )


# ============================================================
# 微信公众号 API
# ============================================================

def get_wechat_token():
    resp = requests.get(
        "https://api.weixin.qq.com/cgi-bin/token",
        params={"grant_type": "client_credential", "appid": WECHAT_APPID, "secret": WECHAT_SECRET},
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    if "access_token" not in data:
        raise RuntimeError(f"获取 access_token 失败: {data}")
    return data["access_token"]


def push_to_draft(token, title, html_content):
    today = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    article = {
        "title": title or f"每日早报 · {today}",
        "author": "RSS Bot",
        "content": html_content,
        "content_source_url": "",
        "digest": f"汽车 & AI 行业每日资讯 · {today}",
        "show_cover_pic": 0,
        "need_open_comment": 0,
    }
    url = f"https://api.weixin.qq.com/cgi-bin/draft/add?access_token={token}"
    resp = requests.post(url, json={"articles": [article]}, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    if data.get("errcode", 0) != 0 and "media_id" not in data:
        raise RuntimeError(f"推送草稿箱失败: {data}")
    print(f"✅ 已推送到草稿箱: {data}")
    return data


# ============================================================
# 主流程
# ============================================================

def main():
    today = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    print(f"{'='*50}\n📰 每日早报生成器 · {today}\n{'='*50}")

    conn = init_db()
    cleanup_old(conn)

    print("\n📡 开始抓取 RSS...")
    auto_articles = fetch_rss_articles("汽车行业", RSS_SOURCES["汽车行业"], conn)
    ai_articles = fetch_rss_articles("AI行业", RSS_SOURCES["AI行业"], conn)
    total = len(auto_articles) + len(ai_articles)
    if total == 0:
        print("⚠️ 今日无新文章，跳过生成")
        conn.close()
        return

    print(f"\n📊 共获取 {total} 篇文章 (汽车 {len(auto_articles)}, AI {len(ai_articles)})")
    brief_data = call_ai_api(auto_articles, ai_articles)

    # 1) 写入 Astro 站点
    write_brief_markdown(brief_data, today, total)

    # 2) 备份 JSON + 公众号 HTML
    OUTPUT_DIR.mkdir(exist_ok=True)
    (OUTPUT_DIR / f"brief_{today}.json").write_text(
        json.dumps(brief_data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    html_content = render_wechat_html(brief_data)
    (OUTPUT_DIR / f"brief_{today}.html").write_text(html_content, encoding="utf-8")
    print(f"💾 公众号 HTML / JSON 已保存到 output/")

    # 3) 推送公众号草稿
    if WECHAT_APPID and WECHAT_SECRET:
        print("\n📤 推送到公众号草稿箱...")
        try:
            token = get_wechat_token()
            push_to_draft(token, f"每日早报 · {today} · 汽车 & AI", html_content)
        except Exception as e:
            print(f"❌ 公众号推送失败: {e}")
    else:
        print("\n⚠️ 未配置公众号，跳过推送")

    conn.close()
    print(f"\n{'='*50}\n🎉 早报生成完成！\n{'='*50}")


if __name__ == "__main__":
    main()
