# Benpdfmd

Benpdfmd 是一个标准化的 PDF 转 Markdown 服务：

- 前端上传 PDF。
- 后端按统一接口调用可插拔转换引擎。
- 自动把输出 Markdown 落盘到本地 `data/markdown/`。
- 已转换内容按 `SHA-256` 去重，不会重复转换（即使文件名不同）。
- 前端支持一键下载已生成的 Markdown。
- 前端支持拖拽上传、上传进度条、历史任务搜索/筛选。
- 支持未来平滑升级转换模型，不改外部 API。

## 已集成转换方式

1. `monkeyocr_v15`（默认配置，科研论文最佳模型）
2. `mineru`（成熟备选，MinerU 2.5 / magic-pdf）
3. `marker`
4. `pymupdf4llm`
5. `pypdf2`（基础兜底）

说明：`monkeyocr_v15` 适配 MonkeyOCR v1.5；若本机未安装则会自动回退到可用引擎。

## 快速开始

```bash
cd Benpdfmd
make install
make db-upgrade
make dev
```

访问：

- Web: `http://127.0.0.1:9950/`
- API Docs: `http://127.0.0.1:9950/docs`

默认账号：

- 用户名：`benbenbuben`
- 密码：`benbenbuben`

## 关键接口

- `POST /api/conversions`：上传并转换（缓存命中返回 `200`，新转换返回 `201`）。
- `GET /api/conversions`：查看历史任务。
- `GET /api/conversions/{id}`：查看单条任务。
- `GET /api/conversions/{id}/markdown`：下载 Markdown 文件。

## 引擎依赖安装

基础依赖（已在 `make install` 中安装）：

- `pypdf2`

可选高阶引擎：

```bash
cd Benpdfmd/apps/api
python3 -m pip install -e ".[engines]"
```

或按需单装：

```bash
python3 -m pip install magic-pdf marker-pdf pymupdf4llm
```

MonkeyOCR（按官方仓库方式安装）：

```bash
git clone https://github.com/Yuliang-Liu/MonkeyOCR
export MONKEYOCR_ROOT=/path/to/MonkeyOCR
```

## 参考依据（模型选择）

- MonkeyOCR v1.5 技术报告（声明在文档解析基准上超过 MinerU2.5）：
  https://arxiv.org/pdf/2511.11912
- MonkeyOCR 官方仓库：
  https://github.com/Yuliang-Liu/MonkeyOCR
- MinerU 官方仓库（工程成熟度高，作为稳健备选）：
  https://github.com/opendatalab/MinerU
