const API_BASE = "/api/v1/drawing-inspector";

const state = {
  job: null,
  items: [],
  selectedItem: null,
};

const elements = {
  uploadForm: document.querySelector("#drawing-upload-form"),
  uploadButton: document.querySelector("#upload-button"),
  jobStatus: document.querySelector("#job-status"),
  jobId: document.querySelector("#job-id"),
  drawingNo: document.querySelector("#drawing-no"),
  pageCount: document.querySelector("#page-count"),
  itemCount: document.querySelector("#item-count"),
  messageBox: document.querySelector("#message-box"),
  itemsBody: document.querySelector("#items-body"),
  itemsSubtitle: document.querySelector("#items-subtitle"),
  itemFilter: document.querySelector("#item-filter"),
  refreshItems: document.querySelector("#refresh-items"),
  selectedItemId: document.querySelector("#selected-item-id"),
  cropPreview: document.querySelector("#crop-preview"),
  reviewForm: document.querySelector("#review-form"),
  rawText: document.querySelector("#review-raw-text"),
  normalizedText: document.querySelector("#review-normalized-text"),
  ocrConfidence: document.querySelector("#review-ocr-confidence"),
  parseConfidence: document.querySelector("#review-parse-confidence"),
  cropPath: document.querySelector("#review-crop-path"),
  name: document.querySelector("#review-name"),
  lower: document.querySelector("#review-lower"),
  upper: document.querySelector("#review-upper"),
  level: document.querySelector("#review-level"),
  status: document.querySelector("#review-status"),
  gauge: document.querySelector("#review-gauge"),
  comment: document.querySelector("#review-comment"),
  saveItem: document.querySelector("#save-item"),
  confirmItem: document.querySelector("#confirm-item"),
  createPlan: document.querySelector("#create-plan"),
  exportExcel: document.querySelector("#export-excel"),
  exportJson: document.querySelector("#export-json"),
  exportAnnotationPdf: document.querySelector("#export-annotation-pdf"),
  exportAnnotationZip: document.querySelector("#export-annotation-zip"),
};

elements.exportExcel.textContent = "导出 Excel";
elements.exportJson.textContent = "导出 JSON";
elements.exportAnnotationPdf.textContent = "导出气泡图 PDF";
elements.exportAnnotationZip.textContent = "导出气泡图 ZIP";

elements.uploadForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const fileInput = document.querySelector("#drawing-file");
  if (!fileInput.files.length) {
    showMessage("请选择 PDF 或图片。", "error");
    return;
  }

  const formData = new FormData();
  formData.append("file", fileInput.files[0]);
  appendIfPresent(formData, "project_id", document.querySelector("#project-id").value);
  appendIfPresent(formData, "customer_id", document.querySelector("#customer-id").value);

  setBusy(true, "识别中...");
  showMessage("正在上传并处理图纸...");
  try {
    const job = await request(`${API_BASE}/jobs`, {
      method: "POST",
      body: formData,
    });
    state.job = job;
    state.items = [];
    state.selectedItem = null;
    renderJob(job);
    if (job.status === "failed") {
      showMessage(job.error_message || "识别失败。请检查 OCR 后端配置。", "error");
      renderItems();
      return;
    }
    await loadItems();
    showMessage(`识别完成，共 ${job.item_count} 个检验项目。`, "success");
  } catch (error) {
    showMessage(error.message, "error");
  } finally {
    setBusy(false);
  }
});

elements.itemFilter.addEventListener("input", renderItems);

elements.refreshItems.addEventListener("click", async () => {
  if (!state.job) {
    showMessage("还没有任务可刷新。", "error");
    return;
  }
  await loadItems();
});

elements.reviewForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  await saveSelectedItem();
});

elements.confirmItem.addEventListener("click", async () => {
  if (!state.selectedItem) {
    return;
  }
  elements.status.value = "confirmed";
  await saveSelectedItem();
});

elements.createPlan.addEventListener("click", async () => {
  if (!state.job) {
    return;
  }
  try {
    const plan = await request(`${API_BASE}/jobs/${state.job.job_id}/inspection-plan`, {
      method: "POST",
    });
    showMessage(`检验计划已保存：${plan.id}`, "success");
  } catch (error) {
    showMessage(error.message, "error");
  }
});

elements.exportExcel.addEventListener("click", () => {
  if (!state.job) {
    return;
  }
  window.open(`${API_BASE}/jobs/${state.job.job_id}/export/excel`, "_blank", "noopener");
});

elements.exportJson.addEventListener("click", () => {
  if (!state.job) {
    return;
  }
  window.open(`${API_BASE}/jobs/${state.job.job_id}/export/json`, "_blank", "noopener");
});

elements.exportAnnotationPdf.addEventListener("click", () => {
  if (!state.job) {
    return;
  }
  window.open(`${API_BASE}/jobs/${state.job.job_id}/export/annotation-pdf`, "_blank", "noopener");
});

elements.exportAnnotationZip.addEventListener("click", () => {
  if (!state.job) {
    return;
  }
  window.open(`${API_BASE}/jobs/${state.job.job_id}/export/annotation-zip`, "_blank", "noopener");
});

function appendIfPresent(formData, key, value) {
  const trimmed = value.trim();
  if (trimmed) {
    formData.append(key, trimmed);
  }
}

async function loadItems() {
  if (!state.job) {
    return;
  }
  try {
    const data = await request(`${API_BASE}/jobs/${state.job.job_id}/items`);
    state.items = data.items || [];
    if (state.selectedItem) {
      state.selectedItem = state.items.find((item) => item.item_id === state.selectedItem.item_id) || null;
    }
    renderItems();
    renderReview();
  } catch (error) {
    showMessage(error.message, "error");
  }
}

async function saveSelectedItem() {
  if (!state.selectedItem) {
    return;
  }

  const payload = {
    raw_text: elements.rawText.value,
    inspection_name: elements.name.value,
    lower_limit: readOptionalNumber(elements.lower.value),
    upper_limit: readOptionalNumber(elements.upper.value),
    inspection_level: elements.level.value,
    review_status: elements.status.value,
    gauge: elements.gauge.value,
    review_comment: elements.comment.value,
  };

  try {
    const item = await request(`${API_BASE}/items/${state.selectedItem.item_id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const index = state.items.findIndex((candidate) => candidate.item_id === item.item_id);
    if (index >= 0) {
      state.items[index] = item;
    }
    state.selectedItem = item;
    renderItems();
    renderReview();
    showMessage("检验项目已保存。", "success");
  } catch (error) {
    showMessage(error.message, "error");
  }
}

function renderJob(job) {
  elements.jobId.textContent = job.job_id || "-";
  elements.drawingNo.textContent = job.drawing_no || "-";
  elements.pageCount.textContent = valueOrDash(job.page_count);
  elements.itemCount.textContent = valueOrDash(job.item_count);
  elements.jobStatus.textContent = job.status || "unknown";
  elements.jobStatus.className = `status-pill ${job.status === "finished" ? "success" : ""} ${
    job.status === "failed" ? "error" : ""
  }`;
  const ready = job.status === "finished";
  elements.createPlan.disabled = !ready;
  elements.exportExcel.disabled = !ready;
  elements.exportJson.disabled = !ready;
  elements.exportAnnotationPdf.disabled = !ready;
  elements.exportAnnotationZip.disabled = !ready;
}

function renderItems() {
  const filter = elements.itemFilter.value.trim().toLowerCase();
  const visibleItems = state.items.filter((item) => {
    if (!filter) {
      return true;
    }
    return [
      item.raw_text,
      item.item_type,
      item.modifier,
      item.tolerance_source,
      item.review_status,
      item.inspection_name,
    ]
      .filter(Boolean)
      .some((value) => String(value).toLowerCase().includes(filter));
  });

  elements.itemsSubtitle.textContent = state.job
    ? `${visibleItems.length} / ${state.items.length} 个检验项目`
    : "上传图纸后显示 OCR 识别和尺寸解析结果。";

  if (!visibleItems.length) {
    elements.itemsBody.innerHTML = '<tr><td colspan="10" class="empty-cell">暂无检验项目</td></tr>';
    return;
  }

  elements.itemsBody.innerHTML = visibleItems
    .map((item) => {
      const selected = state.selectedItem && state.selectedItem.item_id === item.item_id;
      const confidence = averageConfidence(item);
      return `
        <tr class="${selected ? "selected" : ""}" data-item-id="${escapeHtml(item.item_id)}">
          <td class="numeric">${item.seq}</td>
          <td>${escapeHtml(item.raw_text)}</td>
          <td>${escapeHtml(item.item_type)}</td>
          <td>${escapeHtml(valueOrDash(item.modifier))}</td>
          <td class="numeric">${valueOrDash(item.quantity)}</td>
          <td>${escapeHtml(valueOrDash(item.tolerance_source))}</td>
          <td class="numeric">${valueOrDash(confidence)}</td>
          <td class="numeric">${valueOrDash(item.lower_limit)}</td>
          <td class="numeric">${valueOrDash(item.upper_limit)}</td>
          <td><span class="badge ${escapeHtml(item.review_status || "")}">${escapeHtml(item.review_status || "-")}</span></td>
        </tr>
      `;
    })
    .join("");

  elements.itemsBody.querySelectorAll("tr[data-item-id]").forEach((row) => {
    row.addEventListener("click", () => {
      state.selectedItem = state.items.find((item) => item.item_id === row.dataset.itemId) || null;
      renderItems();
      renderReview();
    });
  });
}

function renderReview() {
  const item = state.selectedItem;
  const fields = [
    elements.rawText,
    elements.name,
    elements.lower,
    elements.upper,
    elements.level,
    elements.status,
    elements.gauge,
    elements.comment,
    elements.saveItem,
    elements.confirmItem,
  ];

  if (!item) {
    elements.selectedItemId.textContent = "未选择";
    elements.cropPreview.innerHTML = "<span>选择一条检验项目查看局部截图</span>";
    elements.normalizedText.textContent = "-";
    elements.ocrConfidence.textContent = "-";
    elements.parseConfidence.textContent = "-";
    elements.cropPath.textContent = "-";
    fields.forEach((field) => {
      field.disabled = true;
    });
    elements.reviewForm.reset();
    return;
  }

  elements.selectedItemId.textContent = item.item_id;
  fields.forEach((field) => {
    field.disabled = false;
  });
  elements.rawText.value = item.raw_text || "";
  elements.name.value = item.inspection_name || "";
  elements.lower.value = item.lower_limit ?? "";
  elements.upper.value = item.upper_limit ?? "";
  elements.level.value = item.inspection_level || "important";
  elements.status.value = item.review_status || "pending";
  elements.gauge.value = item.gauge || "";
  elements.comment.value = item.review_comment || "";
  elements.normalizedText.textContent = valueOrDash(item.normalized_text);
  elements.ocrConfidence.textContent = valueOrDash(formatNumber(item.ocr_confidence));
  elements.parseConfidence.textContent = valueOrDash(formatNumber(item.parse_confidence));
  elements.cropPath.textContent = valueOrDash(item.crop_path || item.crop_url);

  if (item.crop_url) {
    elements.cropPreview.innerHTML = `<img src="${escapeHtml(item.crop_url)}" alt="图纸局部截图" />`;
  } else {
    elements.cropPreview.innerHTML = "<span>没有局部截图</span>";
  }
}

function setBusy(isBusy, label = "处理中...") {
  elements.uploadButton.disabled = isBusy;
  elements.uploadButton.textContent = isBusy ? label : "上传并识别";
}

function showMessage(message, type = "") {
  elements.messageBox.textContent = message || "";
  elements.messageBox.className = `message-box ${type}`;
}

async function request(url, options = {}) {
  const response = await fetch(url, options);
  const contentType = response.headers.get("content-type") || "";
  const data = contentType.includes("application/json") ? await response.json() : await response.text();
  if (!response.ok) {
    const detail = typeof data === "object" && data.detail ? data.detail : response.statusText;
    throw new Error(Array.isArray(detail) ? JSON.stringify(detail) : detail);
  }
  return data;
}

function readOptionalNumber(value) {
  if (value === "") {
    return null;
  }
  return Number(value);
}

function averageConfidence(item) {
  if (typeof item.ocr_confidence !== "number" || typeof item.parse_confidence !== "number") {
    return "-";
  }
  return formatNumber((item.ocr_confidence + item.parse_confidence) / 2);
}

function formatNumber(value) {
  if (typeof value !== "number" || Number.isNaN(value)) {
    return value;
  }
  return Number(value.toFixed(4));
}

function valueOrDash(value) {
  return value === null || value === undefined || value === "" ? "-" : value;
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}
