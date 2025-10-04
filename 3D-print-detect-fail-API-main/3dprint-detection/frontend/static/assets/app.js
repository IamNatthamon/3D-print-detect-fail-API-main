// frontend/static/assets/app.js
"use strict";

document.addEventListener("DOMContentLoaded", () => {
  // ------------------------
  // Cache DOM
  // ------------------------
  const uploadBtn     = document.getElementById("uploadBtn");
  const fileInput     = document.getElementById("fileInput");
  const genKeyBtn     = document.getElementById("genKeyBtn");
  const apiKeyInput   = document.getElementById("apiKeyInput");
  const clearKeyBtn   = document.getElementById("clearKeyBtn");
  const cardContainer = document.getElementById("cardContainer");
  const replaceUrlEl  = document.getElementById("replaceUrl");   // <input readonly> (optional)
  const copyCurlBtn   = document.getElementById("copyCurlBtn");  // <button> (optional)

  if (!uploadBtn || !fileInput || !genKeyBtn || !apiKeyInput || !clearKeyBtn || !cardContainer) {
    console.error("Missing DOM elements. Check IDs in index.html");
    return;
  }

  // ------------------------
  // Constants & state
  // ------------------------
  const MAX_UPLOAD_BYTES = 20 * 1024 * 1024; // 20MB (ต้องตรงกับ backend)
  const hasApiKey = () => Boolean(apiKeyInput.value?.trim());
  let isUploading = false; // ป้องกันดับเบิลคลิก

  // ------------------------
  // Helpers
  // ------------------------
  const withCacheBuster = (url) =>
    url.includes("?") ? `${url}&_=${Date.now()}` : `${url}?_=${Date.now()}`;

  function setApiKey(apiKey, cardId) {
    apiKeyInput.value = apiKey || "";
    if (cardId) {
      apiKeyInput.dataset.cardId = cardId;
    } else {
      delete apiKeyInput.dataset.cardId;
    }
    apiKeyInput.readOnly = true;
    apiKeyInput.title = "Click to copy";

    // อัปเดต Replace URL (โชว์เมื่อมี cardId)
    if (replaceUrlEl) {
      if (cardId) {
        const url = `${location.origin}/cards/${encodeURIComponent(cardId)}/replace`;
        replaceUrlEl.value = url;
        replaceUrlEl.parentElement?.classList.remove("d-none");
      } else {
        replaceUrlEl.value = "";
        replaceUrlEl.parentElement?.classList.add("d-none");
      }
    }

    // เปิด/ปิดปุ่ม Copy cURL ตามการมีคีย์
    if (copyCurlBtn) copyCurlBtn.disabled = !apiKey;
  }

  function clearApiKey() {
    apiKeyInput.value = "";
    delete apiKeyInput.dataset.cardId;
    apiKeyInput.readOnly = false;
    apiKeyInput.title = "";
    if (replaceUrlEl) {
      replaceUrlEl.value = "";
      replaceUrlEl.parentElement?.classList.add("d-none");
    }
    if (copyCurlBtn) copyCurlBtn.disabled = true;
  }

  async function copyToClipboard(text) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      return false;
    }
  }

  function buildCurlCommand(apiKey, cardId) {
    // เปลี่ยน /path/to/file.jpg เป็น path จริงก่อนรัน
    const fileArg = '"/path/to/file.jpg"';
    const base = location.origin;

    if (cardId) {
      // แบบมี card_id ใน path
      return [
        `curl -X POST "${base}/cards/${encodeURIComponent(cardId)}/replace"`,
        `-H "x-api-key: ${apiKey}"`,
        `-F "image=@${fileArg}"`,
      ].join(" \\\n  ");
    }
    // fallback: ไม่มี card_id → ให้ backend map จากคีย์
    return [
      `curl -X POST "${base}/cards/replace"`,
      `-H "x-api-key: ${apiKey}"`,
      `-F "image=@${fileArg}"`,
    ].join(" \\\n  ");
  }

  function createLoadingCard() {
    const loading = document.createElement("div");
    loading.className = "col-md-6 mb-4";
    loading.innerHTML = `
      <div class="card">
        <div class="card-body">Uploading & processing...</div>
      </div>`;
    cardContainer.prepend(loading);
    return loading;
  }

  function renderCard(result) {
    const col = document.createElement("div");
    col.className = "col-md-6 mb-4";

    const imgUrl = withCacheBuster(result.detected_image_url);

    col.innerHTML = `
      <div class="card" data-card-id="${result.card_id}">
        <img src="${imgUrl}" class="card-img-top" />
        <div class="card-body">
          <div class="d-flex align-items-baseline gap-2">
            <span class="fw-semibold">status :</span>
            <h5 class="card-title mb-0">${result.status}</h5>
          </div>
        </div>
      </div>
    `;
    cardContainer.prepend(col);
  }

  function updateExistingCard(result) {
    const cardId = result.card_id;
    const existing = document.querySelector(`[data-card-id="${cardId}"]`);
    if (!existing) return false;

    const img = existing.querySelector("img");
    if (img) img.src = withCacheBuster(result.detected_image_url);

    const title = existing.querySelector(".card-title");
    if (title) title.textContent = result.status;

    existing.classList.add("selected");
    return true;
  }

  async function ensureImageOk(url) {
    try {
      const resp = await fetch(url, { method: "GET", cache: "no-store" });
      console.log("[ensureImageOk]", url, resp.status);
      return resp.ok;
    } catch (e) {
      console.error("[ensureImageOk] error", url, e);
      return false;
    }
  }

  // ------------------------
  // Events: copy actions
  // ------------------------
  apiKeyInput.addEventListener("click", async () => {
    if (!apiKeyInput.value) return;
    const ok = await copyToClipboard(apiKeyInput.value);
    if (ok) apiKeyInput.select();
  });

  if (replaceUrlEl) {
    replaceUrlEl.addEventListener("click", async () => {
      if (!replaceUrlEl.value) return;
      const ok = await copyToClipboard(replaceUrlEl.value);
      if (ok) replaceUrlEl.select();
    });
  }

  if (copyCurlBtn) {
    copyCurlBtn.addEventListener("click", async () => {
      const apiKey = apiKeyInput.value.trim();
      if (!apiKey) return alert("ยังไม่มี API key");
      const cardId = apiKeyInput.dataset.cardId || "";
      const cmd = buildCurlCommand(apiKey, cardId);
      const ok = await copyToClipboard(cmd);
      alert(ok ? `✅ คัดลอก cURL แล้ว\n\n${cmd}` : "คัดลอกไม่สำเร็จ");
    });
  }

  // ------------------------
  // Events: key generation
  // ------------------------
  genKeyBtn.addEventListener("click", async () => {
    genKeyBtn.disabled = true;
    genKeyBtn.textContent = "Generating...";
    try {
      const res = await fetch("/cards/genkey", {
        method: "POST",
        credentials: "include", // ส่ง cookie session ให้แน่ใจว่าใช้ sid เดิม
      });
      if (!res.ok) throw new Error(`Gen key failed (${res.status})`);
      const data = await res.json(); // {card_id, api_key, expires_at}
      setApiKey(data.api_key, data.card_id);

      // Auto-copy cURL พร้อม card_id + api_key
      const cmd = buildCurlCommand(data.api_key, data.card_id);
      await copyToClipboard(cmd);
      alert("✅ คัดลอกคำสั่ง cURL แล้ว\n\n" + cmd);
    } catch (e) {
      alert(e.message || "Generate key failed");
      console.error(e);
    } finally {
      genKeyBtn.disabled = false;
      genKeyBtn.textContent = "Generate Key";
    }
  });

  clearKeyBtn.addEventListener("click", clearApiKey);

  // ------------------------
  // Events: upload flow
  // ------------------------
  uploadBtn.addEventListener("click", () => fileInput.click());

  fileInput.addEventListener("change", async () => {
    const file = fileInput.files[0];
    if (!file) return;
    if (isUploading) return;
    isUploading = true;

    if (file.size > MAX_UPLOAD_BYTES) {
      alert("File too large! Max 20MB.");
      isUploading = false;
      fileInput.value = "";
      return;
    }

    const loading = createLoadingCard();

    try {
      const fd = new FormData();
      fd.append("image", file);

      let usedReplace = false;
      let res;

      // ถ้ามีคีย์ → แทนที่ (ถ้ามี card_id จะใช้ path param)
      if (hasApiKey()) {
        usedReplace = true;
        const apiKey = apiKeyInput.value.trim();
        const cardId = apiKeyInput.dataset.cardId;

        if (cardId) {
          res = await fetch(`/cards/${encodeURIComponent(cardId)}/replace`, {
            method: "POST",
            headers: { "x-api-key": apiKey },
            body: fd,
            credentials: "include", // สำคัญ: คง sid เดิม
          });
        } else {
          // ให้ backend map จากคีย์
          res = await fetch(`/cards/replace`, {
            method: "POST",
            headers: { "x-api-key": apiKey },
            body: fd,
            credentials: "include",
          });
        }

        // ถ้าคีย์ไม่เวิร์ก → ล้างคีย์ + fallback ไปสร้างการ์ดใหม่
        if (res.status === 401) {
          clearApiKey();
          res = await fetch(`/cards`, { method: "POST", body: fd, credentials: "include" });
          usedReplace = false; // กลายเป็น create
        }
      } else {
        // ไม่มีคีย์ → สร้างใหม่
        res = await fetch(`/cards`, { method: "POST", body: fd, credentials: "include" });
      }

      if (!res.ok) throw new Error(`Upload failed (${res.status})`);
      const data = await res.json();

      // แทนที่ loading ด้วยผลลัพธ์
      loading.remove();

      // แสดงผล
      if (usedReplace) {
        // อัปเดตการ์ดเดิมถ้ามี, ไม่งั้นเพิ่มใหม่
        const updated = updateExistingCard(data);
        if (!updated) {
          console.warn("No existing card in DOM; creating a new one.");
          renderCard(data);
        }
        // one-shot: ใช้เสร็จล้างคีย์อัตโนมัติ
        clearApiKey();
      } else {
        // create ปกติ → เพิ่มการ์ดใหม่
        renderCard(data);
      }
    } catch (e) {
      console.error(e);
      loading.innerHTML = `
        <div class="card border-danger">
          <div class="card-body text-danger">Error: ${e.message}</div>
        </div>`;
      setTimeout(() => loading.remove(), 4000);
    } finally {
      if (loading.isConnected) loading.remove();
      isUploading = false;
      fileInput.value = ""; // อนุญาตอัปโหลดไฟล์เดิมซ้ำได้
    }
  });
});
