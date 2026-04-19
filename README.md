# 📰 RSS 每日早报站点 · 汽车 & AI

基于 RSS + AI 的全自动每日早报，自动渲染为静态站点并部署到 **GitHub Pages**。
保留对接微信公众号草稿箱的能力。

- 🕐 北京时间每天 07:00 自动跑（GitHub Actions）
- 📡 多源 RSS 抓取 + 规则黑名单 + AI 语义提炼
- 🧠 AI 输出结构化字段：亮点新闻、分类点评、行业大事、标签
- 🌙 Astro 静态站点（深色主题，纯前端）
- 📅 自动按日期/分类生成「本周/本月亮点」「行业大事」「分类」「归档」页面
- 📤 仍可推送到微信公众号草稿箱

## 站点结构

```
/                            今日早报 + 本周亮点 + 行业大事 + 最近早报
/brief/<YYYY-MM-DD>/         单期完整早报
/highlights/week|month/      跨期亮点（按 importance + 日期排序）
/category/                   全部分类与热门标签
/category/<分类名>/          单分类全部资讯
/archive/                    全部归档（含月份索引）
/archive/<YYYY>/<MM>/        月度归档 + 月度亮点
```

## 工作流

`.github/workflows/daily-brief.yml`:

1. **generate**（cron / 手动触发）：
   - 跑 `daily_brief.py` 抓 RSS、调 AI、生成 `src/content/briefs/<date>.md` + `output/brief_<date>.html`
   - commit + push 新 markdown 与 `history.db`（持久化去重数据库）
2. **build**（generate 完成 / push 触发）：
   - `npm run build` 生成 `dist/`
3. **deploy**：发布到 GitHub Pages

## 配置 Secrets

进入仓库 `Settings` → `Secrets and variables` → `Actions`：

| Secret | 说明 | 必填 |
|---|---|---|
| `API_KEY` | Kimi/Claude/OpenAI 兼容 API Key | ✅ |
| `API_BASE_URL` | 默认 `https://api.moonshot.cn/v1` | 可选 |
| `API_MODEL` | 默认 `kimi-k2.5` | 可选 |
| `WECHAT_APPID` | 公众号 AppID | 可选 |
| `WECHAT_SECRET` | 公众号 AppSecret | 可选 |

## 启用 GitHub Pages

1. `Settings` → `Pages` → Source 选 **GitHub Actions**
2. 第一次部署后，Pages URL 会出现在 Actions 的 deploy job 输出里
3. Astro `site` / `base` 会从 `actions/configure-pages@v5` 自动读取，
   本地预览也能跑（本地默认 `https://example.github.io/`）

## 本地开发

```bash
npm install
npm run dev          # http://localhost:4321
npm run build        # 输出 dist/
```

跑早报生成器：

```bash
pip install -r requirements.txt
API_KEY=sk-xxx python daily_brief.py
```

会写入 `src/content/briefs/<today>.md`，`npm run dev` 即时可见。

## 自定义

| 想改什么 | 改哪里 |
|---|---|
| RSS 源 | `daily_brief.py` 的 `RSS_SOURCES` |
| 黑名单 / 长度阈值 | `BLACKLIST_KEYWORDS` / `MIN_CONTENT_LENGTH` |
| AI Prompt | `PROMPT_TEMPLATE` |
| 颜色 / 主题 | `tailwind.config.mjs` + `src/styles/global.css` |
| 页面布局 | `src/pages/`、`src/components/` |
| 页面字段（schema） | `src/content/config.ts` |

## 目录结构

```
├── daily_brief.py                # 抓取 + AI + 写 markdown + 公众号
├── requirements.txt
├── astro.config.mjs
├── tailwind.config.mjs
├── package.json
├── public/favicon.svg
├── src/
│   ├── content/
│   │   ├── config.ts             # 内容集合 schema
│   │   └── briefs/<date>.md      # 每日一篇
│   ├── lib/briefs.ts             # 取数 / 聚合工具
│   ├── components/               # Nav / Footer / BriefCard / HighlightItem ...
│   ├── layouts/BaseLayout.astro
│   ├── pages/                    # 路由
│   └── styles/global.css
├── .github/workflows/daily-brief.yml
└── output/                       # 公众号 HTML 备份（git 忽略）
```

## 费用

- GitHub Actions：公开仓库免费，私有 2000 分钟/月
- AI API：每日约 ¥0.5–1
- GitHub Pages：免费

## 注意

- `history.db` 是去重 SQLite，会随 Actions 一起 commit，请勿手动删
- 个人订阅号没有自动发布 API，公众号侧仍需手动从草稿箱发布
- 部分 RSS 源在国内访问不稳定，Actions 在海外节点通常无影响
