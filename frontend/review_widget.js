(function () {
  const style = document.createElement("style");
  style.textContent = `
    .ms-side-head {
      background: #ffffff;
      padding: 13px 16px;
      border-bottom: 1px solid #e2e8f0;
      display: flex;
      flex-direction: column;
      gap: 10px;
      flex: none;
    }
    .ms-side-title-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }
    .ms-side-title-group {
      display: flex;
      align-items: center;
      gap: 7px;
      min-width: 0;
    }
    .ms-side-title {
      font-size: 15px;
      font-weight: 800;
      color: #0f172a;
    }
    .ms-side-count {
      background: #dcfce7;
      color: #166534;
      font-size: 11.5px;
      font-weight: 700;
      padding: 2px 9px;
      border-radius: 999px;
      flex: none;
    }
    .ms-expand-btn {
      background: #f5f3ff;
      color: #5b21b6;
      border: 1px solid #ddd6fe;
      border-radius: 999px;
      padding: 5px 12px;
      font-size: 12px;
      font-weight: 700;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 5px;
      white-space: nowrap;
      box-shadow: 0 2px 6px rgba(91, 33, 182, 0.08);
      transition: background 0.18s ease, box-shadow 0.18s ease, transform 0.14s ease, border-color 0.18s ease;
    }
    .ms-expand-btn:hover {
      background: #ede9fe;
      border-color: #c4b5fd;
      transform: translateY(-1px);
      box-shadow: 0 0 0 4px rgba(139, 92, 246, 0.18), 0 5px 12px rgba(91, 33, 182, 0.18);
    }
    .ms-expand-btn:active {
      transform: scale(0.96);
      box-shadow: 0 0 0 5px rgba(139, 92, 246, 0.24), 0 2px 6px rgba(91, 33, 182, 0.16);
    }

    .ms-open-form-btn {
      width: 100%;
      background: #15803d;
      color: #ffffff;
      border: none;
      border-radius: 10px;
      padding: 10px 14px;
      font-size: 13.5px;
      font-weight: 700;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      box-shadow: 0 2px 6px rgba(21, 128, 61, 0.22);
    }
    .ms-open-form-btn:hover { background: #166534; }

    /* বড় গ্যালারি ভিউ (Expanded Full-Width Mode) */
    #msRevSidebar.ms-expanded {
      position: fixed;
      top: 62px;
      left: 0;
      right: 0;
      bottom: 0;
      width: 100vw;
      height: calc(100dvh - 62px);
      z-index: 25;
      background: #f1f5f9;
    }
    #msRevSidebar.ms-expanded .ms-side-head {
      flex-direction: row;
      align-items: center;
      justify-content: space-between;
      padding: 12px 28px;
      box-shadow: 0 2px 8px rgba(15, 23, 42, 0.05);
    }
    #msRevSidebar.ms-expanded .ms-side-title-row {
      flex: 1;
      justify-content: flex-start;
      gap: 14px;
    }
    #msRevSidebar.ms-expanded .ms-side-title {
      font-size: 17px;
    }
    #msRevSidebar.ms-expanded .ms-expand-btn {
      background: #fee2e2;
      color: #b91c1c;
      border: 1px solid #fecaca;
      border-radius: 999px;
      padding: 6px 14px;
      font-size: 12.5px;
      box-shadow: 0 2px 6px rgba(185, 28, 28, 0.1);
    }
    #msRevSidebar.ms-expanded .ms-expand-btn:hover {
      background: #fecaca;
      border-color: #fca5a5;
      transform: translateY(-1px);
      box-shadow: 0 0 0 4px rgba(239, 68, 68, 0.18), 0 5px 12px rgba(185, 28, 28, 0.18);
    }
    #msRevSidebar.ms-expanded .ms-expand-btn:active {
      transform: scale(0.96);
      box-shadow: 0 0 0 5px rgba(239, 68, 68, 0.24), 0 2px 6px rgba(185, 28, 28, 0.16);
    }
    #msRevSidebar.ms-expanded .ms-open-form-btn {
      width: auto;
      padding: 9px 18px;
    }
    #msRevSidebar.ms-expanded .ms-submit-box {
      max-width: 560px;
      width: calc(100% - 32px);
      margin: 14px auto 0;
      border: 1px solid #cbd5e1;
      border-radius: 14px;
      box-shadow: 0 8px 24px rgba(15, 23, 42, 0.08);
    }
    #msRevSidebar.ms-expanded .ms-rev-scroll {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(330px, 1fr));
      gap: 16px;
      align-content: start;
      padding: 20px 28px 28px;
    }
    #msRevSidebar.ms-expanded .ms-rev-card {
      padding: 15px;
      border-radius: 14px;
      display: flex;
      flex-direction: column;
    }
    #msRevSidebar.ms-expanded .ms-rev-text {
      font-size: 14.5px;
      line-height: 1.55;
    }
    #msRevSidebar.ms-expanded .ms-delivery-photo {
      max-height: 270px;
      margin-top: auto;
    }
    #msRevSidebar.ms-expanded .ms-load-status,
    #msRevSidebar.ms-expanded .ms-empty-wall {
      grid-column: 1 / -1;
    }

    /* ক্যামেরা ও মতামত জমা দেওয়ার ফর্ম বক্স */
    .ms-submit-box {
      display: none;
      background: #ffffff;
      border-bottom: 1px solid #cbd5e1;
      padding: 12px 14px;
      flex-direction: column;
      gap: 9px;
      flex: none;
    }
    .ms-submit-box.open { display: flex; }
    .ms-submit-top {
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 12.5px;
      font-weight: 700;
      color: #166534;
    }
    .ms-close-form {
      background: #f1f5f9;
      border: none;
      color: #475569;
      padding: 3px 9px;
      border-radius: 6px;
      font-size: 12px;
      cursor: pointer;
    }
    .ms-rev-msg {
      display: none;
      font-size: 12px;
      line-height: 1.4;
      padding: 7px 10px;
      border-radius: 8px;
    }
    .ms-rev-msg.warn { display: block; background: #fef3c7; color: #92400e; border: 1px solid #fcd34d; }
    .ms-rev-msg.error { display: block; background: #fee2e2; color: #991b1b; border: 1px solid #fca5a5; }
    .ms-rev-msg.ok { display: block; background: #dcfce7; color: #166534; border: 1px solid #86efac; }

    .ms-submit-box input[type="text"] {
      width: 100%;
      padding: 8px 11px;
      border: 1px solid #cbd5e1;
      border-radius: 8px;
      font-size: 13px;
      outline: none;
    }
    .ms-submit-box input[type="text"]:focus { border-color: #15803d; }

    .ms-camera-row {
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .ms-cam-capture-btn {
      flex: 1;
      background: #f0fdf4;
      color: #15803d;
      border: 1.5px dashed #16a34a;
      border-radius: 8px;
      padding: 9px 10px;
      font-size: 13px;
      font-weight: 700;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
    }
    .ms-cam-capture-btn.ready {
      background: #dcfce7;
      border-style: solid;
      color: #14532d;
    }
    .ms-photo-preview {
      display: none;
      width: 100%;
      max-height: 140px;
      object-fit: cover;
      border-radius: 8px;
      border: 1px solid #cbd5e1;
    }
    .ms-post-btn {
      background: #15803d;
      color: #ffffff;
      border: none;
      padding: 9px 14px;
      border-radius: 8px;
      font-size: 13.5px;
      font-weight: 700;
      cursor: pointer;
    }
    .ms-post-btn:disabled { background: #94a3b8; cursor: not-allowed; }

    /* স্ক্রলযোগ্য ফিডব্যাক ও বাজারের ছবির তালিকা */
    .ms-rev-scroll {
      flex: 1;
      overflow-y: auto;
      padding: 12px 14px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }
    .ms-rev-card {
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 12px;
      padding: 12px;
      box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
    }
    .ms-card-user-row {
      display: flex;
      align-items: center;
      gap: 9px;
      margin-bottom: 8px;
    }
    .ms-avatar {
      width: 34px;
      height: 34px;
      border-radius: 50%;
      background: #dcfce7;
      color: #166534;
      font-weight: 800;
      font-size: 14px;
      display: flex;
      align-items: center;
      justify-content: center;
      flex: none;
      overflow: hidden;
      border: 1px solid #bbf7d0;
    }
    .ms-avatar img {
      width: 100%;
      height: 100%;
      object-fit: cover;
    }
    .ms-user-meta {
      flex: 1;
      min-width: 0;
    }
    .ms-name-line {
      display: flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
    }
    .ms-mess-title {
      font-size: 13.5px;
      font-weight: 700;
      color: #0f172a;
    }
    .ms-verified-pill {
      display: inline-flex;
      align-items: center;
      gap: 3px;
      background: #dcfce7;
      color: #15803d;
      font-size: 10.5px;
      font-weight: 700;
      padding: 1.5px 7px;
      border-radius: 999px;
      border: 1px solid #86efac;
    }
    .ms-time-text {
      font-size: 11px;
      color: #64748b;
      margin-top: 1px;
    }
    .ms-rev-text {
      font-size: 13.5px;
      color: #1e293b;
      line-height: 1.45;
      margin-bottom: 8px;
    }
    .ms-rev-items {
      font-size: 11.5px;
      color: #475569;
      background: #f8fafc;
      padding: 5px 8px;
      border-radius: 6px;
      margin-bottom: 8px;
      border: 1px solid #f1f5f9;
    }
    .ms-delivery-photo {
      width: 100%;
      max-height: 220px;
      object-fit: cover;
      border-radius: 9px;
      display: block;
      background: #e2e8f0;
      cursor: zoom-in;
      transition: opacity 0.15s ease;
    }
    .ms-delivery-photo:hover {
      opacity: 0.92;
    }
    .ms-load-status {
      text-align: center;
      font-size: 12px;
      font-weight: 600;
      color: #64748b;
      padding: 8px 4px 12px;
    }

    /* ফুল-স্ক্রিন ছবি জুম পপ-আপ (Lightbox) */
    .ms-lightbox {
      position: fixed;
      inset: 0;
      background: rgba(15, 23, 42, 0.86);
      display: none;
      align-items: center;
      justify-content: center;
      z-index: 150;
      padding: 18px;
    }
    .ms-lightbox.open {
      display: flex;
    }
    .ms-lightbox-card {
      background: #ffffff;
      border-radius: 16px;
      max-width: 760px;
      width: 100%;
      max-height: 92dvh;
      overflow: hidden;
      display: flex;
      flex-direction: column;
      box-shadow: 0 24px 48px rgba(0, 0, 0, 0.4);
    }
    .ms-lightbox-img-wrap {
      background: #0f172a;
      display: flex;
      align-items: center;
      justify-content: center;
      position: relative;
      max-height: 68dvh;
    }
    .ms-lightbox-img-wrap img {
      max-width: 100%;
      max-height: 68dvh;
      object-fit: contain;
      display: block;
    }
    .ms-lightbox-close {
      position: absolute;
      top: 12px;
      right: 12px;
      background: rgba(15, 23, 42, 0.78);
      color: #ffffff;
      border: 1px solid rgba(255, 255, 255, 0.25);
      border-radius: 999px;
      padding: 6px 14px;
      font-size: 13px;
      font-weight: 700;
      cursor: pointer;
    }
    .ms-lightbox-close:hover {
      background: #dc2626;
    }
    .ms-lightbox-info {
      padding: 14px 18px;
      display: flex;
      flex-direction: column;
      gap: 6px;
    }

    @media (max-width: 900px) {
      .ms-expand-btn { display: none; }
    }
  `;
  document.head.appendChild(style);

  const sidebar = document.getElementById("msRevSidebar");
  if (!sidebar) return;

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text == null ? "" : String(text);
    return div.innerHTML;
  }

  // গোপনীয়তা সুরক্ষায় শুধুমাত্র নামের প্রথম অংশ ও প্রধান জোন/এলাকা দেখানো
  function formatPublicName(rawName) {
    const clean = String(rawName || "").trim();
    if (!clean) return "মেস";
    const firstPart = clean.split(/[\s,/-]+/).filter(Boolean)[0] || clean;
    return firstPart.slice(0, 18);
  }

  function formatPublicZone(rawZone) {
    const clean = String(rawZone || "").trim();
    if (!clean) return "";
    const primaryZone = clean.split(/[,\-/()]+/).map((s) => s.trim()).filter(Boolean)[0] || clean;
    return primaryZone.slice(0, 20);
  }

  sidebar.innerHTML = `
    <div class="ms-side-head">
      <div class="ms-side-title-row">
        <div class="ms-side-title-group">
          <h2 class="ms-side-title">মেস ফিডব্যাক ও বাজারের ছবি</h2>
          <span class="ms-side-count" id="msRevCount">0</span>
        </div>
        <button type="button" class="ms-expand-btn" id="msExpandWallBtn" title="ফিডব্যাক ও ছবিগুলো বড় স্ক্রিনে দেখুন">⤢ বড় করে দেখুন</button>
      </div>
      <button type="button" class="ms-open-form-btn" id="msOpenFormBtn">+ মতামত ও ছবি দিন</button>
    </div>

    <form class="ms-submit-box" id="msRevForm" novalidate>
      <div class="ms-submit-top">
        <span>আপনার বাজারের ছবি ও মতামত দিন</span>
        <button type="button" class="ms-close-form" id="msCloseFormBtn">✕ বন্ধ করুন</button>
      </div>
      <div class="ms-rev-msg" id="msRevMsg"></div>
      <input type="text" id="msRevPin" maxlength="8" inputmode="numeric" placeholder="ডেলিভারি রসিদের ৬ সংখ্যার পিন দিন" />
      <div class="ms-camera-row">
        <input type="file" id="msRevPhoto" accept="image/*" capture="environment" hidden />
        <button type="button" class="ms-cam-capture-btn" id="msCamBtn">📷 ক্যামেরা দিয়ে বাজারের ছবি তুলুন</button>
      </div>
      <img id="msPhotoPreview" class="ms-photo-preview" alt="Captured Preview" />
      <input type="text" id="msRevComment" maxlength="200" placeholder="সবজি ও ডেলিভারি সম্পর্কে আপনার মতামত লিখুন..." />
      <button type="submit" class="ms-post-btn" id="msRevSubmit">পোস্ট করুন</button>
    </form>

    <div class="ms-rev-scroll" id="msRevWall">লোড হচ্ছে...</div>
  `;

  // ফুল-স্ক্রিন ছবি দেখার মডাল তৈরি
  const lightbox = document.createElement("div");
  lightbox.className = "ms-lightbox";
  lightbox.innerHTML = `
    <div class="ms-lightbox-card">
      <div class="ms-lightbox-img-wrap">
        <img id="msLbImg" src="" alt="বাজারের বড় ছবি" />
        <button type="button" class="ms-lightbox-close" id="msLbClose">✕ বন্ধ করুন</button>
      </div>
      <div class="ms-lightbox-info">
        <div class="ms-name-line">
          <span class="ms-mess-title" id="msLbTitle"></span>
          <span class="ms-verified-pill">✓ Verified</span>
          <span class="ms-time-text" id="msLbTime" style="margin-left:auto;"></span>
        </div>
        <div class="ms-rev-text" id="msLbComment" style="margin-bottom:2px;"></div>
        <div class="ms-rev-items" id="msLbItems" style="margin-bottom:0;"></div>
      </div>
    </div>
  `;
  document.body.appendChild(lightbox);

  const expandBtn = sidebar.querySelector("#msExpandWallBtn");
  const openFormBtn = sidebar.querySelector("#msOpenFormBtn");
  const closeFormBtn = sidebar.querySelector("#msCloseFormBtn");
  const formBox = sidebar.querySelector("#msRevForm");
  const msgBox = sidebar.querySelector("#msRevMsg");
  const pinInput = sidebar.querySelector("#msRevPin");
  const photoInput = sidebar.querySelector("#msRevPhoto");
  const camBtn = sidebar.querySelector("#msCamBtn");
  const photoPreview = sidebar.querySelector("#msPhotoPreview");
  const commentInput = sidebar.querySelector("#msRevComment");
  const submitBtn = sidebar.querySelector("#msRevSubmit");
  const wall = sidebar.querySelector("#msRevWall");

  let previewObjectUrl = null;
  const PAGE_SIZE = 25;
  let currentOffset = 0;
  let hasMoreReviews = false;
  let isLoadingReviews = false;
  let isExpanded = false;

  function setExpanded(state) {
    isExpanded = Boolean(state);
    sidebar.classList.toggle("ms-expanded", isExpanded);
    expandBtn.textContent = isExpanded ? "✕ চ্যাটে ফিরুন" : "⤢ বড় করে দেখুন";
    expandBtn.title = isExpanded ? "আগের চ্যাট স্ক্রিনে ফিরে যান" : "ফিডব্যাক ও ছবিগুলো বড় স্ক্রিনে দেখুন";
  }

  expandBtn.addEventListener("click", () => {
    setExpanded(!isExpanded);
  });

  function openLightbox(imgSrc, title, time, comment, items) {
    document.getElementById("msLbImg").src = imgSrc;
    document.getElementById("msLbTitle").textContent = title;
    document.getElementById("msLbTime").textContent = time;
    document.getElementById("msLbComment").textContent = comment;
    document.getElementById("msLbItems").textContent = `🛒 ${items}`;
    lightbox.classList.add("open");
  }

  function closeLightbox() {
    lightbox.classList.remove("open");
    document.getElementById("msLbImg").src = "";
  }

  lightbox.querySelector("#msLbClose").addEventListener("click", closeLightbox);
  lightbox.addEventListener("click", (e) => {
    if (e.target === lightbox) closeLightbox();
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (lightbox.classList.contains("open")) {
        closeLightbox();
      } else if (isExpanded) {
        setExpanded(false);
      }
    }
  });

  // ছবির ওপর ক্লিক করলে বড় করে দেখানো
  wall.addEventListener("click", (e) => {
    const img = e.target.closest(".ms-delivery-photo");
    if (!img) return;
    openLightbox(
      img.src,
      img.dataset.title || "মেস বাজার",
      img.dataset.time || "",
      img.dataset.comment || "",
      img.dataset.items || ""
    );
  });

  function clearPreviewUrl() {
    if (previewObjectUrl) {
      URL.revokeObjectURL(previewObjectUrl);
      previewObjectUrl = null;
    }
  }

  function showNotice(text, type = "warn") {
    msgBox.textContent = text;
    msgBox.className = `ms-rev-msg ${type}`;
  }

  openFormBtn.addEventListener("click", () => {
    const auth = window.MessBazarAuth || window.MessOSAuth;
    if (auth && auth.ensureProfile) {
      auth.ensureProfile(() => {
        formBox.classList.add("open");
        pinInput.focus();
      });
    } else {
      formBox.classList.add("open");
      pinInput.focus();
    }
  });

  closeFormBtn.addEventListener("click", () => {
    formBox.classList.remove("open");
  });

  camBtn.addEventListener("click", () => photoInput.click());

  photoInput.addEventListener("change", () => {
    const file = photoInput.files && photoInput.files[0];
    clearPreviewUrl();

    if (!file) {
      camBtn.classList.remove("ready");
      camBtn.textContent = "📷 ক্যামেরা দিয়ে বাজারের ছবি তুলুন";
      photoPreview.style.display = "none";
      return;
    }

    if (!file.type || !file.type.startsWith("image/")) {
      photoInput.value = "";
      camBtn.classList.remove("ready");
      camBtn.textContent = "📷 ক্যামেরা দিয়ে বাজারের ছবি তুলুন";
      photoPreview.style.display = "none";
      showNotice("⚠️ শুধুমাত্র ক্যামেরার তোলা ছবি বা ইমেজ ফাইল গ্রহণযোগ্য। অন্য কোনো ফাইল দেওয়া যাবে না।", "error");
      return;
    }

    previewObjectUrl = URL.createObjectURL(file);
    camBtn.classList.add("ready");
    camBtn.textContent = "✔ বাজারের ছবি যুক্ত হয়েছে (বদলাতে চাপুন)";
    photoPreview.src = previewObjectUrl;
    photoPreview.style.display = "block";
    showNotice("📷 ছবি যুক্ত হয়েছে! এবার ৬ সংখ্যার পিন ও মতামত লিখে 'পোস্ট করুন' চাপুন।", "ok");
  });

  function compressImage(file) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      const tempUrl = URL.createObjectURL(file);

      img.onload = () => {
        URL.revokeObjectURL(tempUrl);
        const canvas = document.createElement("canvas");
        const MAX_W = 720;
        const scale = Math.min(1, MAX_W / img.width);
        canvas.width = Math.round(img.width * scale);
        canvas.height = Math.round(img.height * scale);
        const ctx = canvas.getContext("2d");
        if (!ctx) {
          reject(new Error("Canvas unavailable"));
          return;
        }
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        canvas.toBlob(
          (blob) => (blob ? resolve(new File([blob], "review.jpg", { type: "image/jpeg" })) : reject(new Error("Blob failed"))),
          "image/jpeg",
          0.68
        );
      };

      img.onerror = () => {
        URL.revokeObjectURL(tempUrl);
        reject(new Error("Invalid image file"));
      };

      img.src = tempUrl;
    });
  }

  formBox.addEventListener("submit", async (e) => {
    e.preventDefault();
    const pin = pinInput.value.replace("#", "").trim();
    const comment = commentInput.value.trim();
    const rawFile = photoInput.files && photoInput.files[0];

    if (!pin) {
      showNotice("🔒 মতামত ও ছবি পোস্ট করতে ডেলিভারি রসিদের ৬ সংখ্যার পিন দিন।", "warn");
      pinInput.focus();
      return;
    }
    if (!rawFile || !rawFile.type.startsWith("image/")) {
      showNotice("📷 ক্যামেরা বাটনে চাপ দিয়ে বাজারের একটি ছবি তুলুন।", "warn");
      return;
    }
    if (comment.length < 3) {
      showNotice("✍️ সবজির মান কেমন পেলেন তা অন্তত এক লাইনে লিখুন।", "warn");
      commentInput.focus();
      return;
    }

    submitBtn.disabled = true;
    submitBtn.textContent = "পোস্ট হচ্ছে...";

    try {
      const compressed = await compressImage(rawFile);
      const fd = new FormData();
      fd.append("delivery_pin", pin);
      fd.append("comment", comment);
      fd.append("photo", compressed);

      const res = await fetch("/api/reviews/submit", { method: "POST", body: fd });
      const data = await res.json();

      if (res.ok) {
        showNotice("✅ " + data.message, "ok");
        formBox.reset();
        clearPreviewUrl();
        camBtn.classList.remove("ready");
        camBtn.textContent = "📷 ক্যামেরা দিয়ে বাজারের ছবি তুলুন";
        photoPreview.style.display = "none";
        await loadWall(true);
      } else {
        showNotice("⚠️ " + (data.detail || "পিনটি সঠিক নয় বা পণ্য এখনো ডেলিভারি হয়নি।"), "error");
      }
    } catch {
      showNotice("⚠️ ছবি আপলোড করতে সমস্যা হয়েছে, আবার চেষ্টা করুন।", "error");
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "পোস্ট করুন";
    }
  });

  function renderReviewCard(r, savedProfile) {
    const safeMess = escapeHtml(formatPublicName(r.mess_name));
    const safeZone = escapeHtml(formatPublicZone(r.zone));
    const safeTime = escapeHtml(r.created_at || "");
    const safeComment = escapeHtml(r.comment || "");
    const safeItems = escapeHtml(r.items_bought || "");
    const safeImgUrl = escapeHtml(r.image_url || "");
    const titleLabel = safeZone ? `${safeMess} (${safeZone})` : safeMess;
    const initial = (safeMess || "M").trim().charAt(0).toUpperCase();

    const isOwnMess =
      savedProfile &&
      savedProfile.avatar_url &&
      formatPublicName(savedProfile.mess_name) === safeMess;
    const avatarHtml = isOwnMess
      ? `<img src="${escapeHtml(savedProfile.avatar_url)}" alt="${safeMess}" />`
      : escapeHtml(initial);

    return `
      <div class="ms-rev-card">
        <div class="ms-card-user-row">
          <div class="ms-avatar">${avatarHtml}</div>
          <div class="ms-user-meta">
            <div class="ms-name-line">
              <span class="ms-mess-title">${titleLabel}</span>
              <span class="ms-verified-pill">✓ Verified</span>
            </div>
            <div class="ms-time-text">${safeTime}</div>
          </div>
        </div>
        <div class="ms-rev-text">${safeComment}</div>
        <div class="ms-rev-items">🛒 ${safeItems}</div>
        <img
          class="ms-delivery-photo"
          src="${safeImgUrl}"
          alt="ডেলিভারি বাজারের ছবি"
          loading="lazy"
          title="বড় করে দেখতে ছবিতে ক্লিক করুন"
          data-title="${titleLabel}"
          data-time="${safeTime}"
          data-comment="${safeComment}"
          data-items="${safeItems}"
        />
      </div>
    `;
  }

  function updateLoadStatus(text) {
    let statusEl = wall.querySelector("#msRevLoadStatus");
    if (!text) {
      if (statusEl) statusEl.remove();
      return;
    }
    if (!statusEl) {
      statusEl = document.createElement("div");
      statusEl.id = "msRevLoadStatus";
      statusEl.className = "ms-load-status";
      wall.appendChild(statusEl);
    }
    statusEl.textContent = text;
  }

  async function loadWall(reset = true) {
    if (isLoadingReviews) return;
    isLoadingReviews = true;

    if (reset) {
      currentOffset = 0;
      hasMoreReviews = false;
      wall.innerHTML = "<div class='ms-load-status'>লোড হচ্ছে...</div>";
    } else {
      updateLoadStatus("আরও পুরনো মতামত লোড হচ্ছে...");
    }

    const auth = window.MessBazarAuth || window.MessOSAuth;
    const savedProfile = auth && auth.getProfile ? auth.getProfile() : null;

    try {
      const res = await fetch(`/api/reviews/wall?limit=${PAGE_SIZE}&offset=${currentOffset}`);
      const data = await res.json();
      const reviews = data.reviews || [];
      const totalCount = typeof data.total_count === "number" ? data.total_count : (currentOffset + reviews.length);

      document.getElementById("msRevCount").textContent = totalCount;

      if (reset) {
        if (!reviews.length) {
          wall.innerHTML = "<p class='ms-empty-wall' style='text-align:center;color:#64748b;padding:30px 12px;font-size:13px;'>এখনো কোনো বাজারের ছবি পোস্ট করা হয়নি। পণ্য হাতে পাওয়ার পর ওপরের '+ মতামত ও ছবি দিন' বাটন থেকে ক্যামেরায় ছবি তুলে পোস্ট করুন!</p>";
          return;
        }
        wall.innerHTML = reviews.map((r) => renderReviewCard(r, savedProfile)).join("");
        wall.scrollTop = 0;
      } else {
        updateLoadStatus("");
        if (reviews.length > 0) {
          const cardsHtml = reviews.map((r) => renderReviewCard(r, savedProfile)).join("");
          wall.insertAdjacentHTML("beforeend", cardsHtml);
        }
      }

      currentOffset += reviews.length;
      hasMoreReviews = Boolean(data.has_more);

      if (hasMoreReviews) {
        updateLoadStatus("আরও পুরনো মতামত দেখতে নিচে স্ক্রল করুন...");
      } else if (currentOffset > PAGE_SIZE) {
        updateLoadStatus("সব মতামত দেখানো হয়েছে");
      } else {
        updateLoadStatus("");
      }
    } catch {
      if (reset) {
        wall.innerHTML = "<p class='ms-empty-wall' style='color:#dc2626;text-align:center;padding:20px;font-size:13px;'>তথ্য লোড করা যায়নি।</p>";
      } else {
        updateLoadStatus("আরও তথ্য লোড করা যায়নি, আবার স্ক্রল করুন।");
      }
    } finally {
      isLoadingReviews = false;
    }
  }

  // ডেস্কটপ ও মোবাইলে নিচে স্ক্রল করলে স্বয়ংক্রিয়ভাবে বাকি সব রিভিউ লোড করা
  wall.addEventListener("scroll", () => {
    if (!hasMoreReviews || isLoadingReviews) return;
    if (wall.scrollTop + wall.clientHeight >= wall.scrollHeight - 120) {
      loadWall(false);
    }
  });

  window.addEventListener(
    "scroll",
    () => {
      if (!hasMoreReviews || isLoadingReviews) return;
      const rect = wall.getBoundingClientRect();
      if (rect.bottom <= window.innerHeight + 160) {
        loadWall(false);
      }
    },
    { passive: true }
  );

  loadWall(true);
})();