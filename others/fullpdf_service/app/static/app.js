const API_PREFIX = "/api/pdf";

const el = {
  doiInput: document.getElementById("doiInput"),
  forceInput: document.getElementById("forceInput"),
  runDownload: document.getElementById("runDownload"),
  runInfo: document.getElementById("runInfo"),
  statusLine: document.getElementById("statusLine"),
  logBox: document.getElementById("logBox"),

  resDoi: document.getElementById("resDoi"),
  resFile: document.getElementById("resFile"),
  resPath: document.getElementById("resPath"),
  resSize: document.getElementById("resSize"),
  resSource: document.getElementById("resSource"),
  resStrategy: document.getElementById("resStrategy"),
};

function appendLog(message) {
  const time = new Date().toLocaleTimeString();
  el.logBox.textContent = `${el.logBox.textContent}[${time}] ${message}\n`;
  el.logBox.scrollTop = el.logBox.scrollHeight;
}

function setStatus(message) {
  el.statusLine.textContent = message;
}

function readDoi() {
  const doi = String(el.doiInput.value || "").trim();
  if (!doi) {
    throw new Error("请先输入 DOI。");
  }
  return doi;
}

function parseContentDispositionFilename(contentDisposition) {
  if (!contentDisposition) return "paper.pdf";
  const utf8Match = contentDisposition.match(/filename\*=UTF-8''([^;]+)/i);
  if (utf8Match) {
    try {
      return decodeURIComponent(utf8Match[1]);
    } catch {
      return utf8Match[1];
    }
  }
  const plainMatch = contentDisposition.match(/filename="?([^";]+)"?/i);
  return plainMatch ? plainMatch[1] : "paper.pdf";
}

function formatSize(bytes) {
  if (!Number.isFinite(bytes) || bytes <= 0) return "-";
  const units = ["B", "KB", "MB", "GB"];
  let value = bytes;
  let unit = units[0];
  for (let i = 1; i < units.length && value >= 1024; i += 1) {
    value /= 1024;
    unit = units[i];
  }
  return `${value.toFixed(value >= 10 ? 1 : 2)} ${unit}`;
}

async function parseError(response) {
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    const payload = await response.json().catch(() => ({}));
    return payload.detail || JSON.stringify(payload);
  }
  return (await response.text()) || `HTTP ${response.status}`;
}

function updateResultGrid(info) {
  el.resDoi.textContent = info.normalized_doi || "-";
  el.resFile.textContent = info.file_name || "-";
  el.resPath.textContent = info.file_path || "-";
  el.resSize.textContent = formatSize(info.file_size);
  el.resSource.textContent = info.source_url || "-";
  el.resStrategy.textContent = info.strategy || "-";
}

async function fetchInfoOnly() {
  const doi = readDoi();
  const force = Boolean(el.forceInput.checked);

  setStatus("正在获取元数据...");
  appendLog(`提交 fetch-info: doi=${doi} force=${force}`);

  const response = await fetch(`${API_PREFIX}/fetch-info`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ doi, force }),
  });

  if (!response.ok) {
    const detail = await parseError(response);
    throw new Error(detail);
  }

  const payload = await response.json();
  updateResultGrid(payload);
  setStatus("元数据获取完成");
  appendLog(`完成: strategy=${payload.strategy} size=${formatSize(payload.file_size)}`);
}

async function fetchAndDownloadPdf() {
  const doi = readDoi();
  const force = Boolean(el.forceInput.checked);

  setStatus("正在调用 agent-browser 下载 PDF...");
  appendLog(`提交 fetch: doi=${doi} force=${force}`);

  const response = await fetch(`${API_PREFIX}/fetch`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ doi, force }),
  });

  if (!response.ok) {
    const detail = await parseError(response);
    throw new Error(detail);
  }

  const contentType = response.headers.get("content-type") || "";
  if (!contentType.includes("application/pdf")) {
    throw new Error(`服务未返回 PDF，Content-Type=${contentType || "(empty)"}`);
  }

  const blob = await response.blob();
  const fileName = parseContentDispositionFilename(response.headers.get("content-disposition"));

  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = fileName;
  anchor.click();
  URL.revokeObjectURL(url);

  const info = {
    normalized_doi: response.headers.get("x-catapedia-doi") || doi,
    file_name: fileName,
    file_path: "(由后端保存于 download_dir)",
    file_size: blob.size,
    source_url: response.headers.get("x-catapedia-source-url") || "",
    strategy: response.headers.get("x-catapedia-strategy") || "unknown",
  };
  updateResultGrid(info);

  setStatus("PDF 下载完成");
  appendLog(`完成: ${fileName} (${formatSize(blob.size)})`);
}

function setBusy(busy) {
  el.runDownload.disabled = busy;
  el.runInfo.disabled = busy;
  if (!busy) return;
  el.runDownload.textContent = "处理中...";
}

function resetBusy() {
  el.runDownload.disabled = false;
  el.runInfo.disabled = false;
  el.runDownload.textContent = "下载 PDF";
}

function bindEvents() {
  el.runDownload.addEventListener("click", async () => {
    setBusy(true);
    try {
      await fetchAndDownloadPdf();
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      setStatus("下载失败");
      appendLog(`错误: ${message}`);
      alert(message);
    } finally {
      resetBusy();
    }
  });

  el.runInfo.addEventListener("click", async () => {
    setBusy(true);
    try {
      await fetchInfoOnly();
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      setStatus("获取元数据失败");
      appendLog(`错误: ${message}`);
      alert(message);
    } finally {
      resetBusy();
    }
  });
}

bindEvents();
appendLog("前端已就绪，等待 DOI 输入。");
