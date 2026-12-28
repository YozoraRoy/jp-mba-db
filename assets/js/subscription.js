/* Issue #31：共用訂閱／登入狀態腳本（原 build_site.py 內聯 SUBSCRIPTION_JS）。
   全站各頁共用同一份：登入狀態 initialMe()（window.mbaInitialMe 掛出，快取的
   Promise）、頁首登入入口、訂閱 Modal／管理頁邏輯。逐頁參數由內聯
   window.MBA_SUB_CONFIG 傳入（須在本檔之前載入）。 */

(function () {
  "use strict";
  var API_BASE = window.MBA_SUB_CONFIG.apiBase;
  var PAGE_LANG = window.MBA_SUB_CONFIG.lang;
  var STR = window.MBA_SUB_CONFIG.strings;
  var PENDING_KEY = window.MBA_SUB_CONFIG.pendingKey;

  function $(id) { return document.getElementById(id); }

  function authStartUrl(returnTo) {
    return API_BASE + "/api/auth/google/start?returnTo=" + encodeURIComponent(returnTo);
  }

  function defaultFilters() {
    return {
      mode: "filters", schoolIds: [],
      lang: "all", applicantTrack: "all", exam: "all", coe: "all", designated: "all",
      notifyEvents: { deadlineT30: true, deadlineT7: true, deadlineT1: true, newSchool: true, deadlineChanged: true, openT3: true, admissionEvents: true, scholarships: true }
    };
  }

  // 首頁當下篩選列的條件（select id 與 assets/js/main.js 一致）。
  function homeFilters() {
    function v(id) { var el = $(id); return el ? el.value : "all"; }
    var f = defaultFilters();
    f.lang = v("lang");
    f.applicantTrack = v("track");
    f.exam = v("exam");
    f.coe = v("coe");
    f.designated = v("designated");
    return f;
  }

  function collectFormFilters() {
    var mode = "filters";
    var radios = document.querySelectorAll('input[name="sub-mode"]');
    for (var i = 0; i < radios.length; i++) { if (radios[i].checked) { mode = radios[i].value; } }
    var schoolIds = [];
    var boxes = document.querySelectorAll('input[name="sub-school"]:checked');
    for (var j = 0; j < boxes.length; j++) { schoolIds.push(boxes[j].value); }
    function fv(id, dflt) { var el = $(id); return el ? el.value : dflt; }
    function cv(id) { var el = $(id); return el ? el.checked : true; }
    return {
      mode: mode, schoolIds: schoolIds,
      lang: fv("sub-lang", "all"), applicantTrack: fv("sub-track", "all"),
      exam: fv("sub-exam", "all"), coe: fv("sub-coe", "all"), designated: fv("sub-designated", "all"),
      notifyEvents: {
        deadlineT30: cv("sub-ev-t30"), deadlineT7: cv("sub-ev-t7"), deadlineT1: cv("sub-ev-t1"),
        newSchool: cv("sub-ev-new"), deadlineChanged: cv("sub-ev-changed"), openT3: cv("sub-ev-open-t3"), admissionEvents: cv("sub-ev-events"), scholarships: cv("sub-ev-scholarships")
      }
    };
  }

  function toggleSchoolList() {
    var wrap = $("sub-school-wrap");
    if (!wrap) return;
    var r = $("sub-mode-schools");
    wrap.style.display = (r && r.checked) ? "" : "none";
  }

  function applyFiltersToForm(f) {
    if (!f) return;
    function sv(id, val) { var el = $(id); if (el && val !== undefined && val !== null) { el.value = val; } }
    sv("sub-lang", f.lang);
    sv("sub-track", f.applicantTrack);
    sv("sub-exam", f.exam);
    sv("sub-coe", f.coe);
    sv("sub-designated", f.designated);
    var mode = (f.mode === "schools") ? "schools" : "filters";
    var r = $("sub-mode-" + mode);
    if (r) { r.checked = true; }
    toggleSchoolList();
    var ids = {};
    (f.schoolIds || []).forEach(function (id) { ids[id] = true; });
    var boxes = document.querySelectorAll('input[name="sub-school"]');
    for (var i = 0; i < boxes.length; i++) { boxes[i].checked = !!ids[boxes[i].value]; }
    var ev = f.notifyEvents || {};
    function sc(id, val) { var el = $(id); if (el) { el.checked = val !== false; } }
    sc("sub-ev-t30", ev.deadlineT30);
    sc("sub-ev-t7", ev.deadlineT7);
    sc("sub-ev-t1", ev.deadlineT1);
    sc("sub-ev-new", ev.newSchool);
    sc("sub-ev-changed", ev.deadlineChanged);
    sc("sub-ev-open-t3", ev.openT3);
    sc("sub-ev-events", ev.admissionEvents);
    sc("sub-ev-scholarships", ev.scholarships);
  }

  function setMsg(text, isError) {
    ["sub-msg", "sub-btn-msg"].forEach(function (id) {
      var m = $(id);
      if (!m) return;
      m.textContent = text || "";
      m.className = "sub-msg" + (isError ? " sub-msg-error" : "");
    });
  }

  function statusLabel(status) {
    if (status === "paused") return STR.statusPaused;
    if (status === "unsubscribed") return STR.statusUnsub;
    return STR.statusActive;
  }

  // Worker 可能回傳 filters（已解析物件）或 filters_json（字串），兩者都接受。
  function subFilters(sub) {
    if (!sub) return null;
    var f = sub.filters || sub.filters_json || null;
    if (typeof f === "string") {
      try { f = JSON.parse(f); } catch (e) { return null; }
    }
    return f;
  }

  function apiMe() {
    return fetch(API_BASE + "/api/subscriptions/me", { credentials: "include" })
      .then(function (res) {
        if (res.status === 401) { return { loggedIn: false }; }
        if (!res.ok) { throw new Error("me:" + res.status); }
        return res.json().then(function (data) { return { loggedIn: true, data: data }; });
      });
  }

  function apiSave(filters, status) {
    return fetch(API_BASE + "/api/subscriptions/me", {
      method: "PUT",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ locale: PAGE_LANG, status: status, filters: filters })
    }).then(function (res) {
      if (!res.ok) { throw new Error("save:" + res.status); }
      return res.json();
    });
  }

  // 首頁載入時查一次登入狀態（決定按鈕文案／頁首入口／管理連結顯示），
  // 結果在同頁內快取共用：登入回來自動彈 Modal 的分支與 /manage/ 載入分支
  // 都用同一份，避免重複呼叫。API 失敗時呼叫端一律視為未登入。
  var initialMePromise = null;
  function initialMe() {
    if (!initialMePromise) { initialMePromise = apiMe(); }
    return initialMePromise;
  }
  // Issue #23 Phase 1：/prep/ 與本頁共用同一份登入狀態（快取的 Promise），
  // 不多發一次 /api/subscriptions/me。prep 頁的獨立 IIFE 透過此掛載點取用。
  window.mbaInitialMe = initialMe;

  // 依登入狀態更新頁首入口與首頁訂閱按鈕文案。
  // 未登入：頁首顯示「登入」按鈕，訂閱按鈕顯示「登入以訂閱」文案，
  // 首頁「管理我的訂閱」連結隱藏。已登入：頁首顯示帳號＋「我的訂閱」連結。
  // 使用者名稱／email 一律以 textContent 輸出，不拼 HTML。
  function updateHeaderAuth(me) {
    var loggedIn = !!(me && me.loggedIn);
    var user = (loggedIn && me.data) ? (me.data.user || null) : null;
    var loginBtn = $("header-login-btn");
    if (loginBtn) { loginBtn.hidden = loggedIn; }
    var account = $("header-account");
    if (account) {
      if (user && (user.displayName || user.email)) {
        account.textContent = user.displayName || user.email;
        account.hidden = false;
      } else { account.hidden = true; }
    }
    var manageLink = $("header-manage-link");
    if (manageLink) { manageLink.hidden = !loggedIn; }
    var subBtn = $("subscribe-btn");
    if (subBtn) { subBtn.textContent = loggedIn ? STR.subscribeBtn : STR.subscribeBtnLogin; }
    var homeManage = $("home-manage-link");
    if (homeManage) { homeManage.hidden = !loggedIn; }
    var heroSignin = $("hero-signin-btn");
    if (heroSignin) { heroSignin.hidden = loggedIn; }
    var heroManage = $("hero-manage-cta");
    if (heroManage) { heroManage.hidden = !loggedIn; }
    var homeRegister = $("home-register");
    if (homeRegister) { homeRegister.hidden = loggedIn; }
  }

  var currentSub = null;
  var currentUser = null;

  function refreshStateUI() {
    var account = $("sub-account");
    if (account) {
      if (currentUser && currentUser.email) {
        account.textContent = STR.signedInAs + currentUser.email;
        account.hidden = false;
      } else { account.hidden = true; }
    }
    var statusLine = $("sub-status-line");
    if (statusLine) {
      if (currentSub) {
        statusLine.textContent = STR.statusPrefix + statusLabel(currentSub.status);
        statusLine.hidden = false;
      } else { statusLine.hidden = true; }
    }
    var pauseBtn = $("sub-pause-btn");
    var resumeBtn = $("sub-resume-btn");
    var unsubBtn = $("sub-unsub-btn");
    if (pauseBtn) { pauseBtn.hidden = !(currentSub && currentSub.status === "active"); }
    if (resumeBtn) { resumeBtn.hidden = !(currentSub && currentSub.status === "paused"); }
    if (unsubBtn) { unsubBtn.hidden = !(currentSub && currentSub.status !== "unsubscribed"); }
    var desc = $("sub-desc");
    if (desc) { desc.textContent = currentSub ? STR.modalDescExisting : STR.modalDesc; }
    var noSub = $("sub-no-sub");
    if (noSub) { noSub.hidden = !!currentSub; }
  }

  function openModal(prefill) {
    var modal = $("sub-modal");
    if (!modal) return;
    if (prefill) { applyFiltersToForm(prefill); }
    else {
      var f = subFilters(currentSub);
      if (f) { applyFiltersToForm(f); } else { applyFiltersToForm(homeFilters()); }
    }
    refreshStateUI();
    setMsg("");
    modal.hidden = false;
  }

  function closeModal() {
    var modal = $("sub-modal");
    if (modal) { modal.hidden = true; }
  }

  function afterSave(result) {
    if (result && result.subscription) {
      currentSub = result.subscription;
      return Promise.resolve();
    }
    return apiMe().then(function (me) {
      if (me.loggedIn && me.data) {
        currentUser = me.data.user || null;
        currentSub = me.data.subscription || null;
      }
    });
  }

  function saveCurrent(status) {
    var filters = collectFormFilters();
    if (filters.mode === "schools" && filters.schoolIds.length === 0) {
      setMsg(STR.pickSchool, true);
      return;
    }
    // 未指定狀態時：目前為 paused 保留 paused，其餘（包含首次登入、callback
    // 先建的 unsubscribed 列）一律傳 active，避免新用戶第一次儲存反而送出
    // "unsubscribed" 而永遠無法啟用。
    var nextStatus = status || (currentSub && currentSub.status === "paused" ? "paused" : "active");
    setMsg(STR.saving);
    apiSave(filters, nextStatus)
      .then(afterSave)
      .then(function () { refreshStateUI(); setMsg(STR.saved); })
      .catch(function () { setMsg(STR.error, true); });
  }

  // 取出登入前暫存的篩選條件（用後即刪；解析失敗視為無暫存）。
  function takePending() {
    var raw = null;
    try { raw = sessionStorage.getItem(PENDING_KEY); } catch (e) {}
    if (!raw) return null;
    try { sessionStorage.removeItem(PENDING_KEY); } catch (e) {}
    try {
      var p = JSON.parse(raw);
      return (p && p.filters) ? p.filters : null;
    } catch (e) { return null; }
  }

  // --- 首頁：訂閱按鈕 ---
  var subBtn = $("subscribe-btn");
  if (subBtn) {
    subBtn.addEventListener("click", function () {
      setMsg("");
      apiMe().then(function (me) {
        if (!me.loggedIn) {
          try { sessionStorage.setItem(PENDING_KEY, JSON.stringify({ filters: homeFilters(), locale: PAGE_LANG })); } catch (e) {}
          window.location.href = authStartUrl((window.location.pathname || "/") + (window.location.search || ""));
          return;
        }
        currentUser = me.data.user || null;
        currentSub = me.data.subscription || null;
        openModal(homeFilters());
      }).catch(function () { setMsg(STR.error, true); });
    });
  }

  // --- 首頁：Google 登入回來後，自動彈出確認 Modal ---
  var modalEl = $("sub-modal");
  if (modalEl) {
    var pending = takePending();
    if (pending) {
      initialMe().then(function (me) {
        if (!me.loggedIn) { setMsg(STR.loginFailed, true); return; }
        currentUser = me.data.user || null;
        currentSub = me.data.subscription || null;
        openModal(pending);
      }).catch(function () { setMsg(STR.error, true); });
    }
  }

  // --- /manage/：載入登入狀態與訂閱 ---
  var manageWrap = $("sub-manage-wrap");
  if (manageWrap) {
    // 信件一鍵退訂：Worker GET /api/subscriptions/unsubscribe 會導向
    // /manage/?unsubscribe=confirm&token=...；GET 本身不退訂（防郵件掃描器預載），
    // 由本頁確認後以 POST 完成退訂。
    (function () {
      var q = new URLSearchParams(window.location.search);
      if (q.get("unsubscribe") !== "confirm") { return; }
      var token = q.get("token") || "";
      if (!token) { setMsg(STR.error, true); return; }
      if (!window.confirm(STR.unsubConfirm)) { return; }
      fetch(API_BASE + "/api/subscriptions/unsubscribe?token=" + encodeURIComponent(token), { method: "POST" })
        .then(function (res) { if (!res.ok) { throw new Error("unsubscribe:" + res.status); } setMsg(STR.saved); })
        .catch(function () { setMsg(STR.error, true); });
    })();
    var loadingEl = $("sub-loading");
    var loginBox = $("sub-login-box");
    initialMe().then(function (me) {
      if (loadingEl) { loadingEl.hidden = true; }
      updateHeaderAuth(me);
      if (!me.loggedIn) {
        if (loginBox) { loginBox.hidden = false; }
        return;
      }
      currentUser = me.data.user || null;
      currentSub = me.data.subscription || null;
      var pendingFilters = takePending();
      if (pendingFilters) { applyFiltersToForm(pendingFilters); }
      else {
        var f = subFilters(currentSub);
        if (f) { applyFiltersToForm(f); } else { applyFiltersToForm(defaultFilters()); }
      }
      refreshStateUI();
      manageWrap.hidden = false;
    }).catch(function () {
      if (loadingEl) { loadingEl.hidden = true; }
      updateHeaderAuth({ loggedIn: false });
      setMsg(STR.error, true);
    });
  }

  // --- 載入時查登入狀態（只查一次，失敗視為未登入）---
  // 決定頁首入口、訂閱按鈕文案與「管理我的訂閱」連結顯示。
  // 失敗時不顯示錯誤、不影響篩選、搜尋與表格渲染。
  // 點擊訂閱按鈕時仍會即時再查一次（狀態可能已變），此處只做初始顯示。
  if ($("subscribe-btn") || $("header-login-btn")) {
    initialMe().then(function (me) {
      currentUser = (me && me.loggedIn && me.data) ? (me.data.user || null) : null;
      currentSub = (me && me.loggedIn && me.data) ? (me.data.subscription || null) : null;
      updateHeaderAuth(me);
    }).catch(function () {
      updateHeaderAuth({ loggedIn: false });
    });
  }

  // --- 共用按鈕綁定（元素不存在的頁面自動跳過） ---
  var saveBtn = $("sub-save-btn");
  if (saveBtn) { saveBtn.addEventListener("click", function () { saveCurrent(currentSub && currentSub.status === "paused" ? "paused" : "active"); }); }
  var pauseBtn = $("sub-pause-btn");
  if (pauseBtn) { pauseBtn.addEventListener("click", function () { saveCurrent("paused"); }); }
  var resumeBtn = $("sub-resume-btn");
  if (resumeBtn) { resumeBtn.addEventListener("click", function () { saveCurrent("active"); }); }
  var unsubBtn = $("sub-unsub-btn");
  if (unsubBtn) {
    unsubBtn.addEventListener("click", function () {
      if (!window.confirm(STR.unsubConfirm)) return;
      saveCurrent("unsubscribed");
    });
  }
  var closeBtn = $("sub-close-btn");
  if (closeBtn) { closeBtn.addEventListener("click", closeModal); }
  if (modalEl) {
    modalEl.addEventListener("click", function (e) { if (e.target === modalEl) { closeModal(); } });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") { closeModal(); } });
  }
  var form = $("sub-form");
  if (form) {
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      saveCurrent(currentSub && currentSub.status === "paused" ? "paused" : "active");
    });
  }
  var modeRadios = document.querySelectorAll('input[name="sub-mode"]');
  for (var k = 0; k < modeRadios.length; k++) {
    modeRadios[k].addEventListener("change", toggleSchoolList);
  }
  var loginBtn = $("sub-login-btn");
  if (loginBtn) {
    loginBtn.addEventListener("click", function () {
      window.location.href = authStartUrl((window.location.pathname || "/") + (window.location.search || ""));
    });
  }
  var headerLoginBtn = $("header-login-btn");
  if (headerLoginBtn) {
    headerLoginBtn.addEventListener("click", function () {
      window.location.href = authStartUrl((window.location.pathname || "/") + (window.location.search || ""));
    });
  }
  // Hero 副 CTA「免費開啟截止提醒」：與訂閱按鈕同一流程（未登入先暫存篩選再登入，
  // 已登入直接開 Modal），不直接跳 Google 登入。
  var heroSigninBtn = $("hero-signin-btn");
  if (heroSigninBtn) {
    heroSigninBtn.addEventListener("click", function () {
      var sb = $("subscribe-btn");
      if (sb) { sb.click(); }
    });
  }
  var registerSigninBtn = $("register-signin-btn");
  if (registerSigninBtn) {
    registerSigninBtn.addEventListener("click", function () {
      window.location.href = authStartUrl((window.location.pathname || "/") + (window.location.search || ""));
    });
  }
  var logoutBtn = $("sub-logout-btn");
  if (logoutBtn) {
    logoutBtn.addEventListener("click", function () {
      fetch(API_BASE + "/api/auth/logout", { method: "POST", credentials: "include" })
        .then(function () { window.location.reload(); })
        .catch(function () { setMsg(STR.error, true); });
    });
  }
})();
