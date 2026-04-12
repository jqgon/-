# 📰 RSS 每日早报 · 汽车 & AI

基于 RSS + Claude AI 的全自动每日行业早报生成器，自动推送到微信公众号草稿箱。

## 功能

- 🕐 每天北京时间早 7:00 自动运行（GitHub Actions）
- 📡 从多个 RSS 源抓取汽车 & AI 行业新闻
- 🗑️ 两层过滤：规则过滤（黑名单关键词 + 内容长度）+ AI 语义过滤
- 🤖 Claude API 提炼总结，附带分析点评
- 🔗 每条资讯保留原文链接
- 📤 自动推送到微信公众号草稿箱
- 💾 本地保存 HTML/JSON 备份

## 快速开始

### 1. Fork 本仓库

点击右上角 `Fork` 按钮，创建你的私有副本。

### 2. 配置 Secrets

进入你的仓库 → `Settings` → `Secrets and variables` → `Actions`，添加以下 Secrets：

| Secret 名称 | 说明 | 必填 |
|---|---|---|
| `CLAUDE_API_KEY` | Anthropic API Key，从 [console.anthropic.com](https://console.anthropic.com/) 获取 | ✅ 是 |
| `WECHAT_APPID` | 微信公众号 AppID | ❌ 可选 |
| `WECHAT_SECRET` | 微信公众号 AppSecret | ❌ 可选 |

> 如果不配置微信 Secrets，早报会生成到 `output/` 目录，你可以手动复制到公众号编辑器。

### 3. 启用 GitHub Actions

进入仓库 → `Actions` 标签 → 点击 `I understand my workflows, go ahead and enable them`

### 4. 手动测试

`Actions` → `Daily Brief Generator` → `Run workflow` → 点击运行。

查看运行日志确认一切正常。之后每天早 7:00（北京时间）会自动执行。

## 自定义

### 修改 RSS 源

编辑 `daily_brief.py` 中的 `RSS_SOURCES` 字典，添加或删除源：

```python
RSS_SOURCES = {
    "汽车行业": [
        {
            "name": "你的源名称",
            "url": "https://example.com/feed/",
            "keywords_filter": [],  # 空列表=全部匹配，非空=标题/摘要需包含任一关键词
        },
    ],
    # ...
}
```

### 修改过滤规则

- **黑名单关键词**：编辑 `BLACKLIST_KEYWORDS` 列表
- **最短内容长度**：修改 `MIN_CONTENT_LENGTH`
- **时间窗口**：修改 `FETCH_HOURS`

### 修改 AI 提示词

编辑 `PROMPT_TEMPLATE` 变量，调整 Claude 的生成风格和格式。

### 修改早报样式

编辑 `WECHAT_HTML_TEMPLATE` 中的 CSS 样式。

## 目录结构

```
├── daily_brief.py              # 主脚本
├── requirements.txt            # Python 依赖
├── history.db                  # 去重数据库（自动生成）
├── output/                     # 每日生成的 HTML 和 JSON
│   ├── brief_2025-01-01.html
│   └── brief_2025-01-01.json
├── .github/
│   └── workflows/
│       └── daily-brief.yml     # GitHub Actions 配置
└── README.md
```

## 费用

- GitHub Actions：私有仓库每月 2000 分钟免费额度，本项目每次运行约 1-2 分钟
- Claude API：每日约 ¥0.5-1（Sonnet 模型）
- **总计：每月约 ¥15-30**

## 注意事项

- 个人订阅号没有自动发布 API，只能推送到草稿箱后手动发布
- 部分 RSS 源可能需要代理才能访问，GitHub Actions 默认在海外节点运行，通常不受影响
- 建议先用 `workflow_dispatch` 手动运行几次，根据生成结果微调 Prompt 和过滤规则
