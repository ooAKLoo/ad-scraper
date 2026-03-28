# Ad Scraper Agent — Architecture

## Pipeline

```
用户输入关键词 (e.g. "beauty")
        │
        ▼
[1] Plan ─── planner.py
│   AI 将关键词拆解为平台特定的细分搜索词
│   "beauty" → Snapchat: [beauty, skincare, makeup, beautyhacks, haircare]
│              Moj:      [beauty, skincare, makeup, indian beauty]
│
        ▼
[2] Map ──── scraper_snapchat.py / scraper_moj.py
│   并行抓取每个细分词
│   Snapchat: 纯 HTTP GET → 解析 __NEXT_DATA__ 嵌入式 JSON
│   Moj:      Playwright 无头浏览器 → 拦截 tag-service API 响应
│   产出: 60-90 条原始视频数据
│
        ▼
[3] Reduce ── analyzer.py → deduplicate_videos()
│   合并 + 按 URL 去重
│   60条 → ~30条
│
        ▼
[4] Filter ── analyzer.py → filter_relevant_videos()
│   AI 判断每条视频与关键词的相关性，丢弃离题内容
│   30条 → ~18条
│
        ▼
[5] Analyze ─ analyzer.py → analyze_videos()
│   AI 生成中文趋势分析报告
│   热门关键词 / 内容风格 / 时长分析 / 头部创作者 / 广告素材建议
│
        ▼
[6] Output ── main.py → build_report()
    文本报告 (output/report_*.txt)
    原始 JSON  (output/report_*.json)
```

## File Structure

```
ad-scraper/
├── main.py               # Pipeline 编排，串联 1→6 步
├── config.py             # 配置：关键词、平台、API Key
├── planner.py            # [1] AI 关键词拆解
├── scraper_snapchat.py   # [2] Snapchat Spotlight 爬虫
├── scraper_moj.py        # [2] Moj 爬虫 + tag 关键词自动解析
├── analyzer.py           # [3][4][5] 去重 / 过滤 / 分析
├── requirements.txt
└── output/
    ├── report_*.txt      # 文本报告
    ├── report_*.json     # 原始数据
    └── .moj_tag_cache.json  # Moj tag 名称→ID 缓存
```

## Platform Details

### Snapchat Spotlight

- **方法**: 纯 HTTP GET，零依赖
- **数据源**: `https://www.snapchat.com/spotlight/topic/{keyword}` 页面内嵌的 `__NEXT_DATA__` JSON
- **数据字段**: 标题、AI关键词、播放量、分享数、评论数、创作者(名称/粉丝数)、视频直链、缩略图、时长、上传日期
- **限制**: 每个 topic 最多返回 25 条；topic 分类由 Snapchat 算法决定，相关性不稳定

### Moj

- **方法**: Playwright 无头浏览器（绕 Cloudflare）+ 拦截内部 API 响应
- **数据源**: `moj-apis.sharechat.com/tag-service/v1.0.0/tag/{id}/feed/popular`
- **数据字段**: 标题、标签、点赞数、时长、语言、音频信息、视频直链、分享链接
- **Tag 解析**: 用户输入英文关键词 → 从 tag 缓存查找对应数字 ID → 首次使用时自动发现 400+ 个 tag 映射
- **限制**: 每个 tag 返回 15 条；需要 Playwright + Chromium

## AI (Doubao)

- **API**: 火山引擎 Ark `/api/v3/responses` 端点
- **模型**: `doubao-seed-2-0-lite-260215`
- **用途**:
  1. 关键词拆解 (planner)
  2. 相关性判断 (filter)
  3. 趋势分析报告 (analyze)

## Usage

```bash
# 基本用法 — 输入关键词，Agent 自动完成所有步骤
python main.py beauty
python main.py beauty fashion

# 使用 config.py 默认配置
python main.py

# 单独测试各模块
python planner.py beauty               # 测试关键词拆解
python scraper_snapchat.py             # 测试 Snapchat 爬虫
python scraper_moj.py beauty dance     # 测试 Moj 爬虫
python scraper_moj.py --discover       # 发现 Moj 可用 tag
```

## Dependencies

```
pip install requests playwright
python -m playwright install chromium
```
