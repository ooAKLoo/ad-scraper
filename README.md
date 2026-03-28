# Ad Scraper — 短视频广告素材趋势抓取工具

自动抓取 Snapchat Spotlight 和 Moj 平台的热门短视频数据，结合 AI 分析生成广告素材趋势报告。

## 工作流程

```
输入关键词 (如 "beauty")
  ↓
[1] Plan    — AI 将关键词拆解为各平台的细分搜索词
[2] Map     — 并行抓取 Snapchat / Moj 视频数据
[3] Reduce  — 合并 + 去重
[4] Filter  — AI 过滤无关内容
[5] Analyze — AI 生成中文趋势分析报告
[6] Output  — 输出文本报告 + JSON 原始数据
```

## 环境准备

### 1. 安装 Python 依赖

```bash
pip install -r requirements.txt
```

### 2. 安装 Playwright 浏览器（Moj 爬虫需要）

```bash
python -m playwright install chromium
```

### 3. 配置环境变量

本项目使用 [豆包（火山引擎 Ark）](https://www.volcengine.com/product/doubao) 作为 AI 分析引擎，需要设置 API Key：

```bash
# 必填 — 豆包 API Key
export DOUBAO_API_KEY="你的API Key"

# 可选 — 自定义 API 地址和模型（有默认值，通常无需修改）
export DOUBAO_API_URL="https://ark.cn-beijing.volces.com/api/v3/responses"
export DOUBAO_MODEL="doubao-seed-2-0-lite-260215"
```

> 建议将环境变量写入 `.env` 文件或 shell 配置（如 `~/.zshrc`），避免每次手动设置。

## 使用方法

### 基本用法

```bash
# 指定关键词，自动完成全部步骤
python main.py beauty

# 多个关键词
python main.py beauty fashion

# 使用 config.py 中的默认关键词
python main.py
```

### 输出文件

运行后会在 `output/` 目录生成：

- `report_YYYYMMDD_HHMMSS.txt` — 可读的文本报告
- `report_YYYYMMDD_HHMMSS.json` — 完整原始数据

### 自定义配置

编辑 `config.py` 可修改：

```python
KEYWORDS = ["beauty", "fashion"]   # 默认关键词
PLATFORMS = ["snapchat", "moj"]    # 要抓取的平台
MAX_VIDEOS_PER_TOPIC = 15          # 每个子话题最大抓取数
```

### 单独测试各模块

```bash
# 测试 AI 关键词拆解
python planner.py beauty

# 测试 Snapchat 爬虫
python scraper_snapchat.py

# 测试 Moj 爬虫
python scraper_moj.py beauty dance

# 发现 Moj 可用 tag
python scraper_moj.py --discover
```

## 项目结构

```
ad-scraper/
├── main.py               # 主入口，编排 6 步 pipeline
├── config.py             # 配置（关键词、平台、API）
├── planner.py            # [1] AI 关键词拆解
├── scraper_snapchat.py   # [2] Snapchat Spotlight 爬虫
├── scraper_moj.py        # [2] Moj 爬虫 + tag 自动解析
├── analyzer.py           # [3][4][5] 去重 / AI 过滤 / AI 分析
├── requirements.txt      # Python 依赖
└── output/               # 输出目录（已 gitignore）
```

## 平台说明

| 平台 | 抓取方式 | 数据来源 |
|------|---------|---------|
| Snapchat Spotlight | 纯 HTTP 请求 | 页面内嵌 `__NEXT_DATA__` JSON |
| Moj | Playwright 无头浏览器 | 拦截内部 API 响应 |

## 注意事项

- Moj 爬虫首次运行时会自动发现并缓存 tag 映射，耗时较长属正常现象
- Snapchat 每个 topic 最多返回约 25 条结果
- 请合理控制抓取频率，避免被平台限流
