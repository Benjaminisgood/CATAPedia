const API = "/api";

// ─── State ───────────────────────────────────────────────────────────────────
const state = {
  downloadJobId: null,
  downloadLogCursor: 0,
  convertJobId: null,
  convertLogCursor: 0,
};

// ─── Element refs ─────────────────────────────────────────────────────────────
const el = {
  doisInput: document.getElementById("doisInput"),
  providerSelect: document.getElementById("providerSelect"),
  downloadOutputDir: document.getElementById("downloadOutputDir"),
  fetcherChips: document.getElementById("fetcherChips"),
  ocrEngineChips: document.getElementById("ocrEngineChips"),
  runDownload: document.getElementById("runDownload"),
  refreshDownloadRecords: document.getElementById("refreshDownloadRecords"),
  downloadStatus: document.getElementById("downloadStatus"),
  downloadLog: document.getElementById("downloadLog"),

  convertInputPath: document.getElementById("convertInputPath"),
  convertOutputDir: document.getElementById("convertOutputDir"),
  parserSelect: document.getElementById("parserSelect"),
  outputFormat: document.getElementById("outputFormat"),
  runConvert: document.getElementById("runConvert"),
  refreshConvertRecords: document.getElementById("refreshConvertRecords"),
  convertStatus: document.getElementById("convertStatus"),
  convertLog: document.getElementById("convertLog"),

  downloadRecordsMeta: document.getElementById("downloadRecordsMeta"),
  downloadRecordsBody: document.getElementById("downloadRecordsBody"),
  filterDoi: document.getElementById("filterDoi"),
  filterDownloadStatus: document.getElementById("filterDownloadStatus"),
  applyDownloadFilter: document.getElementById("applyDownloadFilter"),

  convertRecordsMeta: document.getElementById("convertRecordsMeta"),
  convertRecordsBody: document.getElementById("convertRecordsBody"),
  filterConvertStatus: document.getElementById("filterConvertStatus"),
  applyConvertFilter: document.getElementById("applyConvertFilter"),
};

// ─── HTTP helpers ─────────────────────────────────────────────────────────────
async function api(path, options) {
  const resp = await fetch(`${API}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!resp.ok) {
    const text = await resp.text();
    throw new Error(text || `HTTP ${resp.status}`);
  }
  if (resp.status === 204) return null;
  return resp.json();
}

// ─── Utility ──────────────────────────────────────────────────────────────────
function escapeHtml(text) {
  return String(text ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function formatDateTime(value) {
  if (!value) return "-";
  const d = new Date(value);
  return isNaN(d.getTime()) ? String(value) : d.toLocaleString();
}

function parseDois(raw) {
  return String(raw || "")
    .split(/[\n,]+/)
    .map((s) => s.trim())
    .filter(Boolean);
}

function basename(path) {
  return String(path || "").split(/[\\/]/).pop();
}

// ─── Log box helpers ──────────────────────────────────────────────────────────
function appendLog(box, line) {
  box.textContent = box.textContent ? `${box.textContent}\n${line}` : line;
  box.scrollTop = box.scrollHeight;
}

function clearLog(box) {
  box.textContent = "";
}

// ─── Load providers/parsers/OCR ───────────────────────────────────────────────
function makeChip(key, label, description, status) {
  // status: "ok" | "warn" | "off"
  const chip = document.createElement("div");
  chip.className = `chip chip-${status}`;
  chip.innerHTML = `<strong>${escapeHtml(label)}</strong><small>${escapeHtml(description)}</small>`;
  chip.title = description;
  return chip;
}

async function loadFetchers() {
  const fetchers = await api("/providers/fetchers");
  el.fetcherChips.innerHTML = "";

  for (const f of fetchers) {
    // configured = green; not configured but key-free (acs/wiley/rsc) = also green;
    // needs key but not set = yellow warning
    const status = f.configured ? "ok" : "warn";
    const label = `${f.key}  ·  ${f.content_type}`;
    const desc = f.configured
      ? f.description
      : `⚠ 未配置  ${f.description}`;
    el.fetcherChips.appendChild(makeChip(f.key, label, desc, status));

    // Only add configured providers to the dropdown
    const opt = document.createElement("option");
    opt.value = f.key;
    opt.textContent = f.configured ? f.key : `${f.key}（未配置）`;
    if (!f.configured) opt.style.color = "#92400e";
    el.providerSelect.appendChild(opt);
  }
}

async function loadParsers() {
  const parsers = await api("/providers/parsers");
  for (const p of parsers) {
    const opt = document.createElement("option");
    opt.value = p.key;
    opt.textContent = `${p.key} (${p.content_type}, priority ${p.priority})`;
    el.parserSelect.appendChild(opt);
  }
}

async function loadOcrEngines() {
  const engines = await api("/providers/ocr-engines");
  el.ocrEngineChips.innerHTML = "";
  for (const e of engines) {
    const status = e.available ? "ok" : "off";
    const desc = e.available
      ? e.description
      : `未安装  ${e.description}  [${e.packages_needed}]`;
    el.ocrEngineChips.appendChild(makeChip(e.key, e.key, desc, status));
  }
}

// ─── Download job ─────────────────────────────────────────────────────────────
async function pollDownloadJob(jobId) {
  if (state.downloadJobId !== jobId) return;
  try {
    const snap = await api(`/download/jobs/${jobId}?from_line=${state.downloadLogCursor}`);
    for (const line of snap.logs ?? []) appendLog(el.downloadLog, line);
    state.downloadLogCursor = snap.next_line ?? state.downloadLogCursor;

    if (snap.status === "queued" || snap.status === "running") {
      el.downloadStatus.textContent = `${snap.status === "queued" ? "排队中" : "执行中"} · job=${jobId.slice(0, 8)}`;
      setTimeout(() => pollDownloadJob(jobId), 1200);
      return;
    }

    if (snap.status === "completed") {
      el.downloadStatus.textContent = "下载完成";
      appendLog(el.downloadLog, `[完成] 成功 ${snap.result?.success_count ?? "?"} 条，失败 ${snap.result?.failed_count ?? "?"} 条`);
      await loadDownloadRecords();
    } else {
      el.downloadStatus.textContent = "下载失败";
      appendLog(el.downloadLog, `[错误] ${snap.error || "未知错误"}`);
    }
  } catch (err) {
    el.downloadStatus.textContent = "状态读取失败";
    appendLog(el.downloadLog, `[client] ${err.message || err}`);
  } finally {
    if (state.downloadJobId === jobId) {
      state.downloadJobId = null;
      state.downloadLogCursor = 0;
      el.runDownload.disabled = false;
      el.runDownload.textContent = "执行下载";
    }
  }
}

async function handleRunDownload() {
  if (state.downloadJobId) {
    alert("已有下载任务在执行，请等待完成。");
    return;
  }
  const dois = parseDois(el.doisInput.value);
  if (!dois.length) {
    alert("请输入至少一个 DOI。");
    return;
  }
  const payload = { dois };
  if (el.providerSelect.value) payload.provider = el.providerSelect.value;
  if (el.downloadOutputDir.value.trim()) payload.output_dir = el.downloadOutputDir.value.trim();

  clearLog(el.downloadLog);
  el.downloadStatus.textContent = "正在创建任务...";
  el.runDownload.disabled = true;
  el.runDownload.textContent = "执行中...";
  appendLog(el.downloadLog, `[client] 提交 ${dois.length} 个 DOI...`);

  try {
    const created = await api("/download/jobs", { method: "POST", body: JSON.stringify(payload) });
    state.downloadJobId = created.job_id;
    state.downloadLogCursor = 0;
    appendLog(el.downloadLog, `[client] 任务已创建: ${created.job_id}`);
    await pollDownloadJob(created.job_id);
  } catch (err) {
    el.downloadStatus.textContent = "任务创建失败";
    appendLog(el.downloadLog, `[client] ${err.message || err}`);
    el.runDownload.disabled = false;
    el.runDownload.textContent = "执行下载";
  }
}

// ─── Convert job ──────────────────────────────────────────────────────────────
async function pollConvertJob(jobId) {
  if (state.convertJobId !== jobId) return;
  try {
    const snap = await api(`/convert/jobs/${jobId}?from_line=${state.convertLogCursor}`);
    for (const line of snap.logs ?? []) appendLog(el.convertLog, line);
    state.convertLogCursor = snap.next_line ?? state.convertLogCursor;

    if (snap.status === "queued" || snap.status === "running") {
      el.convertStatus.textContent = `${snap.status === "queued" ? "排队中" : "执行中"} · job=${jobId.slice(0, 8)}`;
      setTimeout(() => pollConvertJob(jobId), 1200);
      return;
    }

    if (snap.status === "completed") {
      el.convertStatus.textContent = "转换完成";
      appendLog(el.convertLog, `[完成] 输出 ${snap.result?.output_count ?? "?"} 个文件`);
      await loadConvertRecords();
    } else {
      el.convertStatus.textContent = "转换失败";
      appendLog(el.convertLog, `[错误] ${snap.error || "未知错误"}`);
    }
  } catch (err) {
    el.convertStatus.textContent = "状态读取失败";
    appendLog(el.convertLog, `[client] ${err.message || err}`);
  } finally {
    if (state.convertJobId === jobId) {
      state.convertJobId = null;
      state.convertLogCursor = 0;
      el.runConvert.disabled = false;
      el.runConvert.textContent = "执行转换";
    }
  }
}

async function handleRunConvert() {
  if (state.convertJobId) {
    alert("已有转换任务在执行，请等待完成。");
    return;
  }
  const inputPath = el.convertInputPath.value.trim();
  if (!inputPath) {
    alert("请填写输入路径。");
    return;
  }
  const payload = { input_path: inputPath, output_format: el.outputFormat.value };
  if (el.convertOutputDir.value.trim()) payload.output_dir = el.convertOutputDir.value.trim();
  if (el.parserSelect.value) payload.parser = el.parserSelect.value;

  clearLog(el.convertLog);
  el.convertStatus.textContent = "正在创建任务...";
  el.runConvert.disabled = true;
  el.runConvert.textContent = "执行中...";
  appendLog(el.convertLog, `[client] 提交转换任务: ${inputPath}`);

  try {
    const created = await api("/convert/jobs", { method: "POST", body: JSON.stringify(payload) });
    state.convertJobId = created.job_id;
    state.convertLogCursor = 0;
    appendLog(el.convertLog, `[client] 任务已创建: ${created.job_id}`);
    await pollConvertJob(created.job_id);
  } catch (err) {
    el.convertStatus.textContent = "任务创建失败";
    appendLog(el.convertLog, `[client] ${err.message || err}`);
    el.runConvert.disabled = false;
    el.runConvert.textContent = "执行转换";
  }
}

// ─── Download records table ───────────────────────────────────────────────────
async function loadDownloadRecords() {
  const params = new URLSearchParams({ limit: 100 });
  if (el.filterDoi.value.trim()) params.set("doi", el.filterDoi.value.trim());
  if (el.filterDownloadStatus.value) params.set("status", el.filterDownloadStatus.value);

  const data = await api(`/download/records?${params}`);
  el.downloadRecordsMeta.textContent = `共 ${data.total} 条`;
  el.downloadRecordsBody.innerHTML = "";

  for (const r of data.items) {
    const statusBadge = `<span class="badge ${r.status === "success" ? "badge-success" : "badge-failed"}">${escapeHtml(r.status)}</span>`;
    const typeBadge = r.content_type ? `<span class="badge badge-type">${escapeHtml(r.content_type)}</span>` : "-";
    const doiCell = r.doi
      ? `<a class="doi-link mono" href="https://doi.org/${escapeHtml(r.doi)}" target="_blank" rel="noopener">${escapeHtml(r.doi)}</a>`
      : "-";
    const fileCell = r.file_path
      ? `<span class="path-cell" title="${escapeHtml(r.file_path)}">${escapeHtml(basename(r.file_path))}</span>`
      : "-";

    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${doiCell}</td>
      <td>${escapeHtml(r.provider)}</td>
      <td>${typeBadge}</td>
      <td>${statusBadge}</td>
      <td class="path-cell">${fileCell}</td>
      <td class="error-cell">${escapeHtml(r.error || "")}</td>
      <td class="mono" style="white-space:nowrap">${escapeHtml(formatDateTime(r.created_at))}</td>
    `;
    el.downloadRecordsBody.appendChild(tr);
  }
}

// ─── Convert records table ────────────────────────────────────────────────────
async function loadConvertRecords() {
  const params = new URLSearchParams({ limit: 100 });
  if (el.filterConvertStatus.value) params.set("status", el.filterConvertStatus.value);

  const data = await api(`/convert/records?${params}`);
  el.convertRecordsMeta.textContent = `共 ${data.total} 条`;
  el.convertRecordsBody.innerHTML = "";

  for (const r of data.items) {
    const statusBadge = `<span class="badge ${r.status === "success" ? "badge-success" : "badge-failed"}">${escapeHtml(r.status)}</span>`;
    const filesHtml = (r.output_files || [])
      .map((f) => `<a class="file-link mono" href="/api/convert/records/${escapeHtml(r.id)}/download" target="_blank">${escapeHtml(basename(f))}</a>`)
      .join("<br>");

    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td class="path-cell" title="${escapeHtml(r.source_file)}">${escapeHtml(basename(r.source_file))}</td>
      <td>${escapeHtml(r.parser || "auto")}</td>
      <td><span class="badge badge-type">${escapeHtml(r.output_format)}</span></td>
      <td>${statusBadge}</td>
      <td>${filesHtml || "-"}</td>
      <td class="error-cell">${escapeHtml(r.error || "")}</td>
      <td class="mono" style="white-space:nowrap">${escapeHtml(formatDateTime(r.created_at))}</td>
    `;
    el.convertRecordsBody.appendChild(tr);
  }
}

// ─── Bind events ──────────────────────────────────────────────────────────────
function bindEvents() {
  el.runDownload.addEventListener("click", () => handleRunDownload().catch((e) => alert(e.message || e)));
  el.refreshDownloadRecords.addEventListener("click", () => loadDownloadRecords().catch((e) => alert(e.message || e)));
  el.applyDownloadFilter.addEventListener("click", () => loadDownloadRecords().catch((e) => alert(e.message || e)));

  el.runConvert.addEventListener("click", () => handleRunConvert().catch((e) => alert(e.message || e)));
  el.refreshConvertRecords.addEventListener("click", () => loadConvertRecords().catch((e) => alert(e.message || e)));
  el.applyConvertFilter.addEventListener("click", () => loadConvertRecords().catch((e) => alert(e.message || e)));
}

// ─── Init ─────────────────────────────────────────────────────────────────────
async function init() {
  bindEvents();
  await Promise.all([loadFetchers(), loadParsers(), loadOcrEngines()]);
  await Promise.all([loadDownloadRecords(), loadConvertRecords()]);
}

init().catch((err) => {
  console.error(err);
  el.downloadLog.textContent = `初始化失败: ${err.message || err}`;
});
