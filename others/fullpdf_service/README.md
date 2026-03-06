# CATAPEDIA FullPDF Service

`fullpdf_service` 使用 [vercel-labs/agent-browser](https://github.com/vercel-labs/agent-browser) 驱动真实浏览器完成 DOI 论文 PDF 获取。

目标接口：前端或 API 传入 DOI，服务自动抓取并返回 PDF 文件。

## 1. 安装依赖

```bash
cd fullpdf_service
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 2. 安装 agent-browser

你可以全局安装：

```bash
npm install -g agent-browser
agent-browser install
```

也可以用 `npx`：

```bash
npx agent-browser install
```

如果使用 `npx`，请在 `.env` 设置：

```env
AGENT_BROWSER_CMD=npx agent-browser
```

## 3. 配置环境变量

```bash
cp .env.example .env
```

至少确认这些变量：
- `AGENT_BROWSER_CMD`
- `DOWNLOAD_DIR`
- `ALLOW_PAGE_PDF_FALLBACK=false`（推荐）
- `ELSEVIER_API_KEY`（10.1016 前缀 DOI 建议配置）
- `SPRINGER_OPEN_ACCESS_KEY` / `SPRINGER_META_API_KEY`（10.1038/10.1007 前缀 DOI 建议配置）

## 4. 启动服务

```bash
uvicorn app.main:app --reload --port 8092
```

打开页面：
- [http://localhost:8092](http://localhost:8092)

## 5. API

### 拉取并返回 PDF

`POST /api/pdf/fetch`

请求体：

```json
{
  "doi": "10.1016/j.apcatb.2021.120123",
  "force": false
}
```

成功后直接返回 `application/pdf` 文件流。

说明：默认不会把“网页打印 PDF”当成成功结果，避免返回平台错误页/拦截页。
此外，服务会按 DOI 前缀优先尝试 Publisher API（Elsevier/Springer）获取候选 PDF 链接，再回退 agent-browser 页面探索。

### 仅返回下载元数据

`POST /api/pdf/fetch-info`

请求体同上，返回 JSON（文件路径、大小、来源 URL、策略等）。

## 6. 关于后续 nanobot 集成

该服务将 `agent-browser` 调用抽象在后端 `AgentBrowserClient` 中，后续你使用 nanobot 自动编排时，可直接复用当前 API 或替换 `AGENT_BROWSER_CMD / PROVIDER` 即可。
