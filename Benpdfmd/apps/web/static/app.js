(() => {
  const form = document.getElementById("convertForm");
  if (!form) {
    return;
  }

  const fileInput = document.getElementById("pdfFile");
  const pickFileButton = document.getElementById("pickFileButton");
  const dropZone = document.getElementById("dropZone");
  const fileMeta = document.getElementById("fileMeta");

  const engineSelect = document.getElementById("engineSelect");
  const optionsJson = document.getElementById("optionsJson");
  const submitButton = document.getElementById("submitButton");

  const uploadProgressBar = document.getElementById("uploadProgressBar");
  const uploadProgressText = document.getElementById("uploadProgressText");

  const resultBox = document.getElementById("convertResult");
  const resultActions = document.getElementById("resultActions");

  const jobsList = document.getElementById("jobsList");
  const refreshJobsButton = document.getElementById("refreshJobsButton");
  const jobsSearchInput = document.getElementById("jobsSearchInput");
  const jobsStatusFilter = document.getElementById("jobsStatusFilter");
  const jobsEngineFilter = document.getElementById("jobsEngineFilter");
  const clearFiltersButton = document.getElementById("clearFiltersButton");
  const jobsFilterSummary = document.getElementById("jobsFilterSummary");

  const metricTotal = document.getElementById("metricTotal");
  const metricSucceeded = document.getElementById("metricSucceeded");
  const metricFailed = document.getElementById("metricFailed");
  const metricCacheHits = document.getElementById("metricCacheHits");

  let selectedFile = null;
  let allJobs = [];
  let sessionCacheHits = 0;

  const escapeHtml = (unsafe) =>
    String(unsafe)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");

  const isPdfFile = (file) => {
    if (!file) {
      return false;
    }
    if (file.type === "application/pdf") {
      return true;
    }
    return file.name.toLowerCase().endsWith(".pdf");
  };

  const formatWhen = (isoTime) => {
    try {
      return new Date(isoTime).toLocaleString();
    } catch {
      return isoTime;
    }
  };

  const formatFileSize = (bytes) => {
    if (!Number.isFinite(bytes) || bytes < 1024) {
      return `${bytes || 0} B`;
    }
    const kb = bytes / 1024;
    if (kb < 1024) {
      return `${kb.toFixed(1)} KB`;
    }
    return `${(kb / 1024).toFixed(2)} MB`;
  };

  const setProgress = (percent, message) => {
    const safePercent = Number.isFinite(percent) ? Math.max(0, Math.min(100, percent)) : 0;
    uploadProgressBar.style.width = `${safePercent}%`;
    if (message) {
      uploadProgressText.textContent = message;
    }
  };

  const resetProgress = () => {
    setProgress(0, "等待上传");
  };

  const setSelectedFile = (file) => {
    if (!file) {
      selectedFile = null;
      fileMeta.textContent = "尚未选择文件";
      return false;
    }

    if (!isPdfFile(file)) {
      selectedFile = null;
      fileMeta.textContent = "仅支持 PDF 文件";
      return false;
    }

    selectedFile = file;
    fileMeta.textContent = `${file.name} · ${formatFileSize(file.size)}`;
    return true;
  };

  const updateMetrics = () => {
    const total = allJobs.length;
    const succeeded = allJobs.filter((job) => job.status === "succeeded").length;
    const failed = allJobs.filter((job) => job.status === "failed").length;

    metricTotal.textContent = String(total);
    metricSucceeded.textContent = String(succeeded);
    metricFailed.textContent = String(failed);
    metricCacheHits.textContent = String(sessionCacheHits);
  };

  const renderJobs = (jobs, totalSourceCount) => {
    if (!Array.isArray(jobs) || jobs.length === 0) {
      const emptyMessage = totalSourceCount > 0 ? "没有匹配筛选条件的记录。" : "还没有转换记录。";
      jobsList.innerHTML = `<p class="empty">${emptyMessage}</p>`;
    } else {
      const html = jobs
        .map((item) => {
          const downloadHtml =
            item.status === "succeeded" && item.stored_md_path
              ? `<a class="download-btn" href="/api/conversions/${item.id}/markdown">下载 MD</a>`
              : "";

          const previewHtml = item.markdown_excerpt
            ? `<pre class="preview">${escapeHtml(item.markdown_excerpt)}</pre>`
            : "";

          const errorHtml = item.error_detail ? `<p class="error-tip">${escapeHtml(item.error_detail)}</p>` : "";

          return `
            <article class="job-card ${escapeHtml(item.status)}">
              <div class="job-top-row">
                <div class="job-title-group">
                  <strong>#${item.id}</strong>
                  <span class="chip">${escapeHtml(item.engine_name)}</span>
                  <span class="chip ${escapeHtml(item.status)}">${escapeHtml(item.status)}</span>
                </div>
                ${downloadHtml}
              </div>
              <p class="job-name">${escapeHtml(item.original_filename)}</p>
              <p class="path">${escapeHtml(item.stored_md_path || "未生成 Markdown 路径")}</p>
              <p class="path">时间: ${escapeHtml(formatWhen(item.created_at))}</p>
              ${previewHtml}
              ${errorHtml}
            </article>
          `;
        })
        .join("");

      jobsList.innerHTML = html;
    }

    if (totalSourceCount === 0) {
      jobsFilterSummary.textContent = "显示全部记录";
    } else {
      jobsFilterSummary.textContent = `显示 ${jobs.length} / ${totalSourceCount} 条记录`;
    }
  };

  const applyFilters = () => {
    const keyword = (jobsSearchInput.value || "").trim().toLowerCase();
    const status = (jobsStatusFilter.value || "").trim().toLowerCase();
    const engine = (jobsEngineFilter.value || "").trim().toLowerCase();

    const filtered = allJobs.filter((job) => {
      if (status && String(job.status).toLowerCase() !== status) {
        return false;
      }
      if (engine && String(job.engine_name).toLowerCase() !== engine) {
        return false;
      }
      if (!keyword) {
        return true;
      }

      const haystack = [
        `#${job.id}`,
        job.original_filename || "",
        job.engine_name || "",
        job.status || "",
        job.error_detail || "",
        job.stored_md_path || "",
      ]
        .join(" ")
        .toLowerCase();

      return haystack.includes(keyword);
    });

    renderJobs(filtered, allJobs.length);
  };

  const parseResponseBody = (xhr) => {
    if (xhr.response && typeof xhr.response === "object") {
      return xhr.response;
    }
    try {
      return JSON.parse(xhr.responseText || "{}");
    } catch {
      return {};
    }
  };

  const uploadWithProgress = (payload) =>
    new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", "/api/conversions", true);
      xhr.responseType = "json";

      xhr.upload.onprogress = (event) => {
        if (!event.lengthComputable) {
          uploadProgressText.textContent = "上传中...";
          return;
        }
        const percent = Math.round((event.loaded / event.total) * 100);
        setProgress(percent, `上传中 ${percent}%`);
      };

      xhr.onload = () => {
        const body = parseResponseBody(xhr);
        resolve({ status: xhr.status, body });
      };

      xhr.onerror = () => {
        reject(new Error("network_error"));
      };

      xhr.send(payload);
    });

  const refreshJobs = async () => {
    try {
      const response = await fetch("/api/conversions?limit=50", { method: "GET" });
      if (!response.ok) {
        return;
      }
      allJobs = await response.json();
      updateMetrics();
      applyFilters();
    } catch {
      // No-op for periodic refresh errors.
    }
  };

  const renderResult = (body, responseStatus) => {
    const isCacheHit = responseStatus === 200 || body.cache_hit === true;
    if (isCacheHit) {
      sessionCacheHits += 1;
    }

    const lines = [
      isCacheHit ? "命中历史内容缓存：未重复转换。" : "已完成新转换。",
      `任务 #${body.id} (${body.status})`,
      `引擎: ${body.engine_name}`,
      `输出: ${body.stored_md_path || "无"}`,
    ];

    if (body.markdown_excerpt) {
      lines.push("\n预览:\n" + body.markdown_excerpt);
    }

    if (body.error_detail) {
      lines.push("\n错误:\n" + body.error_detail);
    }

    resultBox.textContent = lines.join("\n");
    metricCacheHits.textContent = String(sessionCacheHits);

    if (body.status === "succeeded") {
      resultActions.innerHTML = `<a class="download-btn" href="/api/conversions/${body.id}/markdown">下载本次 Markdown</a>`;
    } else {
      resultActions.innerHTML = "";
    }
  };

  const preventDefaults = (event) => {
    event.preventDefault();
    event.stopPropagation();
  };

  ["dragenter", "dragover", "dragleave", "drop"].forEach((eventName) => {
    dropZone.addEventListener(eventName, preventDefaults);
  });

  ["dragenter", "dragover"].forEach((eventName) => {
    dropZone.addEventListener(eventName, () => {
      dropZone.classList.add("drag-active");
    });
  });

  ["dragleave", "drop"].forEach((eventName) => {
    dropZone.addEventListener(eventName, () => {
      dropZone.classList.remove("drag-active");
    });
  });

  dropZone.addEventListener("drop", (event) => {
    const files = Array.from(event.dataTransfer?.files || []);
    if (files.length === 0) {
      return;
    }

    const candidate = files.find((item) => isPdfFile(item)) || files[0];
    if (!setSelectedFile(candidate)) {
      resultBox.textContent = "拖拽失败：仅支持 PDF 文件。";
      return;
    }

    try {
      const dataTransfer = new DataTransfer();
      dataTransfer.items.add(candidate);
      fileInput.files = dataTransfer.files;
    } catch {
      // Some browsers may block assignment; selectedFile fallback is enough.
    }
  });

  dropZone.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      fileInput.click();
    }
  });

  pickFileButton.addEventListener("click", () => {
    fileInput.click();
  });

  fileInput.addEventListener("change", () => {
    const file = fileInput.files?.[0];
    if (!setSelectedFile(file)) {
      resultBox.textContent = "请选择 PDF 文件。";
    }
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();

    const file = selectedFile || fileInput?.files?.[0];
    if (!file || !isPdfFile(file)) {
      resultBox.textContent = "请先选择 PDF 文件。";
      return;
    }

    const payload = new FormData();
    payload.append("file", file);
    payload.append("engine", engineSelect.value || "");
    payload.append("options_json", optionsJson.value || "{}");

    submitButton.disabled = true;
    resultBox.textContent = "正在处理上传和去重检查，请稍候...";
    resultActions.innerHTML = "";
    setProgress(0, "上传准备中...");

    try {
      const response = await uploadWithProgress(payload);
      setProgress(100, "上传完成，正在处理转换结果...");

      if (response.status < 200 || response.status >= 300) {
        resultBox.textContent = `转换失败: ${response.body.detail || response.status}`;
        return;
      }

      renderResult(response.body, response.status);
      await refreshJobs();
      setProgress(100, "任务完成");
    } catch (error) {
      resultBox.textContent = `请求失败: ${String(error)}`;
      setProgress(0, "上传失败");
    } finally {
      submitButton.disabled = false;
    }
  });

  jobsSearchInput.addEventListener("input", applyFilters);
  jobsStatusFilter.addEventListener("change", applyFilters);
  jobsEngineFilter.addEventListener("change", applyFilters);

  clearFiltersButton.addEventListener("click", () => {
    jobsSearchInput.value = "";
    jobsStatusFilter.value = "";
    jobsEngineFilter.value = "";
    applyFilters();
  });

  refreshJobsButton?.addEventListener("click", refreshJobs);

  resetProgress();
  refreshJobs();
  setInterval(refreshJobs, 15000);
})();
