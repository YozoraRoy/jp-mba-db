(() => {
  const pageLang = document.documentElement.lang === "zh-Hant" ? "zh-Hant" : "en";

  const LABELS = {
    en: {
      unknown: "Not confirmed",
      notApplicable: "N/A",
      resultCount: (shown, total) => `Showing ${shown} / ${total} programs`,
      urgencyUrgent: (d) => (d === 0 ? "🔴 Due Today!" : `🔴 Urgent · ${d}d left`),
      urgencyTight: (d) => `🟠 Tight · ${d}d left`,
      urgencyPlenty: (d) => `🟢 Plenty · ${d}d left`,
      urgencyRolling: "⚪ Rolling / Check Site",
      deadlineKindDocuments: "documents must arrive",
      deadlineKindOverseas: "overseas arrive / Japan postmark",
      badgeTrackWorkingOnly: "Working Only",
      badgeWorkingNoExam: "Working: No Exam",
      badgeWorkingYesExam: "Working: Exam",
      badgeGeneralNoExam: "General: No Exam",
      badgeGeneralYesExam: "General: Exam",
      badgeWorkingUnknownExam: "Working: Exam TBC",
      badgeGeneralUnknownExam: "General: Exam TBC",
      badgeCoeOk: "Official COE Confirmed",
      badgeCoeCheck: "Confirm COE in Advance",
      badgeCoeUnknown: "Not confirmed",
      badgeDesigYes: "Designated +10",
      badgeDesigNo: "Non-designated",
      badgeDesigUnknown: "Not confirmed",
      ratioPrefix: "Ratio: ",
      officialLink: "Official Admissions ↗",
      dlSchool: "University & Program",
      dlDeadline: "Deadlines & Status",
      dlExam: "Screening & Exams",
      dlCoe: "Student Visa (COE)",
      dlTuition: "Est. Total Tuition",
      dlLiving: "Living Cost (Program)",
      dlTotal: "Total Cost",
      livingSub: (region, monthly, months) => `${region} · ¥${monthly.toLocaleString("en-US")}/mo × ${months} mo`,
      totalSub: "Tuition + living cost",
      dlHsp: "HSP Academic Pts",
      dlFocus: "Competition & Core Focus",
      badgeInteractionHigh: "Interaction: High",
      badgeInteractionMedium: "Interaction: Medium",
      badgeInteractionLow: "Interaction: Low",
      dlSchedule: "Class Schedule",
      badgeScheduleDaytime: "Weekday Daytime",
      badgeScheduleEveningWeekend: "Evenings / Weekends",
      badgeScheduleMixed: "Daytime + Evenings/Weekends",
      badgeScheduleOnline: "Mostly Online",
      badgeScheduleUnknown: "Schedule Not Stated",
      scheduleSourceLabel: "Official schedule source ↗",
    },
    "zh-Hant": {
      unknown: "未確認",
      notApplicable: "不適用",
      resultCount: (shown, total) => `顯示 ${shown} / ${total} 筆課程`,
      urgencyUrgent: (d) => (d === 0 ? "🔴 今天截止" : `🔴 緊急 · 剩 ${d} 天`),
      urgencyTight: (d) => `🟠 有點趕 · 剩 ${d} 天`,
      urgencyPlenty: (d) => `🟢 充裕 · 剩 ${d} 天`,
      urgencyRolling: "⚪ 滾動／依官網梯次",
      deadlineKindDocuments: "正本必着",
      deadlineKindOverseas: "國外必着／國內消印",
      badgeTrackWorkingOnly: "僅限社會人",
      badgeWorkingNoExam: "社會人免筆試",
      badgeWorkingYesExam: "社會人須筆試",
      badgeGeneralNoExam: "進學者免筆試",
      badgeGeneralYesExam: "進學者須筆試",
      badgeWorkingUnknownExam: "社會人筆試未確認",
      badgeGeneralUnknownExam: "進學者筆試未確認",
      badgeCoeOk: "官方確認可辦 COE",
      badgeCoeCheck: "需事前確認 COE",
      badgeCoeUnknown: "未確認",
      badgeDesigYes: "指定校 +10",
      badgeDesigNo: "無指定校",
      badgeDesigUnknown: "未確認",
      ratioPrefix: "倍率：",
      officialLink: "官方招生頁 ↗",
      dlSchool: "學校與專攻",
      dlDeadline: "出願期限與狀態",
      dlExam: "選考方式與筆試",
      dlCoe: "COE 簽證狀態",
      dlTuition: "預估總學費",
      dlLiving: "生活成本（修業期間）",
      dlTotal: "總成本",
      livingSub: (region, monthly, months) => `${region} · 月額 ¥${monthly.toLocaleString("en-US")} × ${months} 個月`,
      totalSub: "學費＋生活成本",
      dlHsp: "HSP 學歷分 (含指定校)",
      dlFocus: "估計倍率與核心課程",
      badgeInteractionHigh: "互動：高",
      badgeInteractionMedium: "互動：中",
      badgeInteractionLow: "互動：低",
      dlSchedule: "上課時段",
      badgeScheduleDaytime: "平日白天",
      badgeScheduleEveningWeekend: "夜間／週末",
      badgeScheduleMixed: "白天＋夜間週末",
      badgeScheduleOnline: "線上為主",
      badgeScheduleUnknown: "時段未明文",
      scheduleSourceLabel: "官方時段來源 ↗",
    },
  }[pageLang];

  let schools = [];
  let interactionById = new Map();
  // Issue #145：生活成本（data/living_costs.json，JASSO 2023 地區月額×修業月數）。
  let livingDoc = null;

  function livingCostYen(school) {
    if (!livingDoc || !livingDoc.schools || !livingDoc.regions) return null;
    const entry = livingDoc.schools[school.id];
    if (!entry) return null;
    const region = livingDoc.regions[entry.regionCode];
    const months = entry.durationMonths;
    if (!region || !(region.monthlyYen > 0) || !(months > 0)) return null;
    return region.monthlyYen * months;
  }

  function totalCostYen(school) {
    const living = livingCostYen(school);
    if (living === null || typeof school.tuitionNum !== "number") return null;
    return Math.round(school.tuitionNum * 10000) + living;
  }

  // 與 scripts/build_site.py format_yen_amount 同步：zh ¥123.4 萬／en ¥1.234M。
  function formatYenAmount(yen) {
    if (yen === null || yen === undefined) return LABELS.unknown;
    if (pageLang === "en") {
      const text = (yen / 1000000).toFixed(3).replace(/0+$/, "").replace(/\.$/, "");
      return `¥${text}M`;
    }
    return `¥${(yen / 10000).toFixed(1)} 萬`;
  }

  function livingCellsHtml(school) {
    const living = livingCostYen(school);
    const total = totalCostYen(school);
    let livingHtml = `<strong>${escapeHtml(formatYenAmount(living))}</strong>`;
    if (living !== null) {
      const entry = livingDoc.schools[school.id];
      const region = livingDoc.regions[entry.regionCode];
      const regionLabel = pageLang === "en" ? region.labelEn : region.labelZh;
      livingHtml += `<div style="margin-top:4px;font-size:0.8rem;color:#475569;">${escapeHtml(LABELS.livingSub(regionLabel || "", region.monthlyYen, entry.durationMonths))}</div>`;
      const note = pageLang === "en" ? entry.regionNoteEn : entry.regionNoteZh;
      if (note) livingHtml += `<div style="margin-top:2px;font-size:0.8rem;color:#475569;">${escapeHtml(note)}</div>`;
    }
    let totalHtml = `<strong>${escapeHtml(formatYenAmount(total))}</strong>`;
    if (total !== null) {
      totalHtml += `<div style="margin-top:4px;font-size:0.8rem;color:#475569;">${escapeHtml(LABELS.totalSub)}</div>`;
    }
    return { livingHtml, totalHtml };
  }

  // 缺資料（null）排序一律最後，不分升降冪。
  function compareNullable(getter, dir) {
    return (a, b) => {
      const va = getter(a);
      const vb = getter(b);
      if (va === null || va === undefined) return vb === null || vb === undefined ? 0 : 1;
      if (vb === null || vb === undefined) return -1;
      return dir === "desc" ? vb - va : va - vb;
    };
  }

  // 專頁連結以 SSG 預渲染列為準：PROGRAM_PAGE_IDS 的單一來源在 Python 端
  // （scripts/content_pages.py），JS 重渲染時沿用 SSR 的 href，
  // 避免在這裡硬編碼一份清單而漂移（曾只剩 3 校）。
  const programHrefById = new Map();
  document.querySelectorAll("#tableBody tr[data-school-id]").forEach((tr) => {
    const a = tr.querySelector(".school-name a[href]");
    if (a) programHrefById.set(tr.getAttribute("data-school-id"), a.getAttribute("href"));
  });

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function trackEvent(eventName, params) {
    try {
      if (typeof window.gtag === "function") {
        window.gtag("event", eventName, params || {});
      }
    } catch {}
  }

  // Unknown ≠ No：缺失、null 或空字串一律顯示「未確認 / Not confirmed」
  function getField(school, key) {
    const val = pageLang === "en" && school.en && school.en[key] !== undefined
      ? school.en[key]
      : school[key];
    if (val === null || val === undefined || String(val).trim() === "") {
      return LABELS.unknown;
    }
    return String(val);
  }

  function getUrgencyInfo(school) {
    const dates = Array.isArray(school.deadlineDates) ? school.deadlineDates : [];
    const now = new Date();
    const todayUtc = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
    let minDays = Infinity;
    let nearest = "";
    for (const dStr of dates) {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(String(dStr))) continue;
      const [y, m, d] = dStr.split("-").map(Number);
      const diff = Math.round((Date.UTC(y, m - 1, d) - todayUtc) / 86400000);
      if (diff >= 0 && diff < minDays) {
        minDays = diff;
        nearest = String(dStr);
      }
    }
    if (minDays !== Infinity) {
      // Issue #108：最近未來日性質（未標籤 = 出願截止）。
      const kind = school.deadlineKinds ? school.deadlineKinds[nearest] : null;
      if (minDays <= 14) return { level: "urgent", daysLeft: minDays, kind };
      if (minDays <= 45) return { level: "tight", daysLeft: minDays, kind };
      return { level: "plenty", daysLeft: minDays, kind };
    }
    if (school.status !== "closed") {
      return { level: "rolling", daysLeft: 9998 };
    }
    return { level: "closed", daysLeft: 9999 };
  }

  function buildUrgencyBadgeHtml(school) {
    const urg = getUrgencyInfo(school);
    const kindSuffix = urg.kind === "documents-arrive"
      ? ` · ${LABELS.deadlineKindDocuments}`
      : urg.kind === "overseas-arrive"
        ? ` · ${LABELS.deadlineKindOverseas}`
        : "";
    if (urg.level === "urgent") return `<span class="badge b-red">${escapeHtml(LABELS.urgencyUrgent(urg.daysLeft) + kindSuffix)}</span>`;
    if (urg.level === "tight") return `<span class="badge b-amber">${escapeHtml(LABELS.urgencyTight(urg.daysLeft) + kindSuffix)}</span>`;
    if (urg.level === "plenty") return `<span class="badge b-green">${escapeHtml(LABELS.urgencyPlenty(urg.daysLeft) + kindSuffix)}</span>`;
    if (urg.level === "rolling") return `<span class="badge b-gray">${escapeHtml(LABELS.urgencyRolling)}</span>`;
    return "";
  }

  function refreshLiveUrgencyBadges() {
    const mapById = new Map(schools.map((s) => [s.id, s]));
    document.querySelectorAll("#tableBody tr[data-school-id]").forEach((tr) => {
      const s = mapById.get(tr.getAttribute("data-school-id"));
      const slot = tr.querySelector(".urgency-slot");
      if (s && slot) {
        slot.outerHTML = `<span class="urgency-slot">${buildUrgencyBadgeHtml(s)}</span>`;
      }
    });
  }

  // Issue #149：上課時段（方案 A 互斥主值）；非法／缺失一律 unknown，不推測。
  const SCHEDULE_BADGES = {
    daytime: ["b-blue", "badgeScheduleDaytime"],
    evening_weekend: ["b-amber", "badgeScheduleEveningWeekend"],
    mixed: ["b-green", "badgeScheduleMixed"],
    online: ["b-green", "badgeScheduleOnline"],
    unknown: ["b-gray", "badgeScheduleUnknown"],
  };
  // 關鍵字搜尋類別詞（中英並列，搜「夜間」「週六」「weekend」皆可命中對應類別）。
  const SCHEDULE_KEYWORDS = {
    daytime: "平日白天 白天 daytime weekday",
    evening_weekend: "夜間 週末 週六 evening evenings weekend weekends saturday",
    mixed: "白天 夜間 週末 週六 daytime evening weekend saturday",
    online: "線上 online",
    unknown: "",
  };
  function scheduleValue(school) {
    return Object.prototype.hasOwnProperty.call(SCHEDULE_BADGES, school.schedule) ? school.schedule : "unknown";
  }
  function scheduleCellHtml(school) {
    const val = scheduleValue(school);
    const [cls, labelKey] = SCHEDULE_BADGES[val];
    const src = typeof school.scheduleSourceUrl === "string" && /^https?:\/\//.test(school.scheduleSourceUrl)
      ? `<div style="margin-top:4px;"><a class="source-link" href="${escapeHtml(school.scheduleSourceUrl)}" target="_blank" rel="noopener noreferrer">${LABELS.scheduleSourceLabel}</a></div>`
      : "";
    return `<td data-col="schedule" data-label="${escapeHtml(LABELS.dlSchedule)}"><span class="badge ${cls}">${escapeHtml(LABELS[labelKey])}</span><div style="margin-top:4px;">${escapeHtml(getField(school, "scheduleNote"))}</div>${src}</td>`;
  }

  function renderTable() {
    if (!schools.length) return;
    const q = document.getElementById("search").value.trim().toLowerCase();
    const lang = document.getElementById("lang").value;
    const status = document.getElementById("status").value;
    const track = document.getElementById("track").value;
    const exam = document.getElementById("exam").value;
    const designated = document.getElementById("designated").value;
    const coe = document.getElementById("coe").value;
    const interactionEl = document.getElementById("interaction");
    const interaction = interactionEl ? interactionEl.value : "all";
    const scheduleEl = document.getElementById("schedule");
    const schedule = scheduleEl ? scheduleEl.value : "all";
    const sort = document.getElementById("sort").value;

    let filtered = schools.filter((s) => {
      // #134 雙語／多梯次語言：有 langs（值域僅「日語」「全英語」）以包含比對，
      // 未設 langs 時 fallback 原 lang 精確比對（單語學校行為不變）。
      if (lang !== "all" && !(Array.isArray(s.langs) && s.langs.length ? s.langs.includes(lang) : s.lang === lang)) return false;
      if (status !== "all" && s.status !== status) return false;
      if (track === "general" && s.applicantTrack === "working_only") return false;
      if (exam !== "all") {
        if (track === "working") {
          if ((s.examWorking || s.exam) !== exam) return false;
        } else if (track === "general") {
          if (s.examGeneral !== exam) return false;
        } else if (s.exam !== exam) {
          return false;
        }
      }
      if (designated !== "all" && s.designated !== designated) return false;
      if (coe !== "all" && s.coe !== coe) return false;
      if (interaction !== "all" && ((interactionById.get(s.id) || {}).interactionLevel || "unknown") !== interaction) return false;
      if (schedule !== "all" && scheduleValue(s) !== schedule) return false;
      if (q) {
        const en = s.en || {};
        const hay = [
          s.name, s.meta, s.deadline, s.examText, s.coeText, s.focus, s.scheduleNote,
          en.name, en.meta, en.deadline, en.examText, en.coeText, en.focus, en.scheduleNote,
          SCHEDULE_KEYWORDS[scheduleValue(s)],
        ].join(" ").toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    if (sort === "deadlineAsc") filtered.sort((a, b) => getUrgencyInfo(a).daysLeft - getUrgencyInfo(b).daysLeft);
    if (sort === "tuitionAsc") filtered.sort(compareNullable((s) => (typeof s.tuitionNum === "number" ? s.tuitionNum : null), "asc"));
    if (sort === "tuitionDesc") filtered.sort(compareNullable((s) => (typeof s.tuitionNum === "number" ? s.tuitionNum : null), "desc"));
    if (sort === "livingAsc") filtered.sort(compareNullable(livingCostYen, "asc"));
    if (sort === "livingDesc") filtered.sort(compareNullable(livingCostYen, "desc"));
    if (sort === "totalAsc") filtered.sort(compareNullable(totalCostYen, "asc"));
    if (sort === "totalDesc") filtered.sort(compareNullable(totalCostYen, "desc"));
    if (sort === "hspDesc") filtered.sort((a, b) => (b.hspMax || 0) - (a.hspMax || 0));
    syncSortHeader(sort);

    const tbody = document.getElementById("tableBody");
    const empty = document.getElementById("emptyState");
    document.getElementById("resultCount").textContent = LABELS.resultCount(filtered.length, schools.length);

    if (filtered.length === 0) {
      tbody.innerHTML = "";
      empty.style.display = "block";
      return;
    }
    empty.style.display = "none";

    tbody.innerHTML = filtered.map((s) => {
      const statusLabel = getField(s, "statusLabel");
      const statusBadge =
        s.status === "open_spring" ? `<span class="badge b-green">${escapeHtml(statusLabel)}</span>` :
        s.status === "open_fall" ? `<span class="badge b-blue">${escapeHtml(statusLabel)}</span>` :
        `<span class="badge b-gray">${escapeHtml(statusLabel)}</span>`;
      const urgencyBadge = `<span class="urgency-slot">${buildUrgencyBadgeHtml(s)}</span>`;

      const exW = s.examWorking || s.exam;
      const exG = s.examGeneral || (s.applicantTrack === "working_only" ? "na" : s.exam);
      // Issue #47：exam=unknown（stub 資料整理中）顯示未確認，不得誤標須筆試。
      const workingBadge =
        exW === "no" ? `<span class="badge b-green">${LABELS.badgeWorkingNoExam}</span>` :
        exW === "yes" ? `<span class="badge b-amber">${LABELS.badgeWorkingYesExam}</span>` :
        `<span class="badge b-gray">${LABELS.badgeWorkingUnknownExam}</span>`;
      const generalBadge =
        s.applicantTrack === "working_only" || exG === "na"
          ? `<span class="badge b-gray">${LABELS.badgeTrackWorkingOnly}</span>`
          : exG === "no"
            ? `<span class="badge b-blue">${LABELS.badgeGeneralNoExam}</span>`
            : exG === "yes"
              ? `<span class="badge b-amber">${LABELS.badgeGeneralYesExam}</span>`
              : `<span class="badge b-gray">${LABELS.badgeGeneralUnknownExam}</span>`;

      const coeBadge =
        s.coe === "confirmed" ? `<span class="badge b-green">${LABELS.badgeCoeOk}</span>` :
        s.coe === "check" ? `<span class="badge b-amber">${LABELS.badgeCoeCheck}</span>` :
        `<span class="badge b-gray">${LABELS.badgeCoeUnknown}</span>`;

      const intLevel = (interactionById.get(s.id) || {}).interactionLevel || "unknown";
      const intBadge = intLevel === "high" ? `<div style="margin-top:4px;"><span class="badge b-amber">${LABELS.badgeInteractionHigh}</span></div>`
        : intLevel === "medium" ? `<div style="margin-top:4px;"><span class="badge b-blue">${LABELS.badgeInteractionMedium}</span></div>`
        : intLevel === "low" ? `<div style="margin-top:4px;"><span class="badge b-green">${LABELS.badgeInteractionLow}</span></div>` : "";

      const desigBadge =
        s.designated === "yes" ? `<span class="badge b-blue">${LABELS.badgeDesigYes}</span>` :
        s.designated === "no" ? `<span class="badge b-gray">${LABELS.badgeDesigNo}</span>` :
        `<span class="badge b-gray">${LABELS.badgeDesigUnknown}</span>`;

      const sourceLinkHtml = s.sourceUrl
        ? `<a class="source-link" data-school-id="${escapeHtml(s.id || "")}" href="${escapeHtml(s.sourceUrl)}" target="_blank" rel="noopener noreferrer">${LABELS.officialLink}</a>`
        : "";

      const progHref = programHrefById.get(s.id);
      const escName = escapeHtml(getField(s, "name"));
      const nameHtml = progHref
        ? `<a href="${escapeHtml(progHref)}" style="color:inherit;text-decoration:none;">${escName}</a>`
        : escName;

      const costCells = livingCellsHtml(s);
      return `
        <tr data-school-id="${escapeHtml(s.id || "")}">
          <td data-col="school" data-label="${escapeHtml(LABELS.dlSchool)}">
            <div class="school-name">${nameHtml}</div>
            <div class="school-meta">${escapeHtml(getField(s, "meta"))}</div>
            ${sourceLinkHtml}
          </td>
          <td data-col="deadline" data-label="${escapeHtml(LABELS.dlDeadline)}">${statusBadge}${urgencyBadge}<div style="margin-top:4px;">${escapeHtml(getField(s, "deadline"))}</div></td>
          ${scheduleCellHtml(s)}
          <td data-col="exam" data-label="${escapeHtml(LABELS.dlExam)}">${workingBadge}${generalBadge}<div style="margin-top:4px;">${escapeHtml(getField(s, "examText"))}</div></td>
          <td data-col="coe" data-label="${escapeHtml(LABELS.dlCoe)}">${coeBadge}<div style="margin-top:4px;">${escapeHtml(getField(s, "coeText"))}</div></td>
          <td data-col="tuition" data-label="${escapeHtml(LABELS.dlTuition)}"><strong>${escapeHtml(getField(s, "tuitionText"))}</strong></td>
          <td data-col="living" data-label="${escapeHtml(LABELS.dlLiving)}">${costCells.livingHtml}</td>
          <td data-col="total" data-label="${escapeHtml(LABELS.dlTotal)}">${costCells.totalHtml}</td>
          <td data-col="hsp" data-label="${escapeHtml(LABELS.dlHsp)}">${desigBadge}<div style="margin-top:4px;font-size:0.8rem;">${escapeHtml(getField(s, "hspDetail"))}</div></td>
          <td data-col="focus" data-label="${escapeHtml(LABELS.dlFocus)}">
            <div style="font-weight:600;color:#334155;">${LABELS.ratioPrefix}${escapeHtml(getField(s, "ratio"))}</div>
            <div style="margin-top:4px;font-size:0.8rem;color:#475569;">${escapeHtml(getField(s, "focus"))}</div>${intBadge}
          </td>
        </tr>
      `;
    }).join("");
  }

  // Issue #145：表頭排序 button 與排序下拉同步（aria-sort 掛在 th 上）。
  const SORT_COLS = ["tuition", "living", "total"];
  function syncSortHeader(sortValue) {
    SORT_COLS.forEach((col) => {
      const btn = document.querySelector(`.th-sort[data-sort-col="${col}"]`);
      if (!btn) return;
      const th = btn.closest("th");
      const indicator = btn.querySelector(".sort-indicator");
      if (sortValue === `${col}Asc` || sortValue === `${col}Desc`) {
        const asc = sortValue === `${col}Asc`;
        if (th) th.setAttribute("aria-sort", asc ? "ascending" : "descending");
        if (indicator) indicator.textContent = asc ? "▲" : "▼";
      } else {
        if (th) th.removeAttribute("aria-sort");
        if (indicator) indicator.textContent = "↕";
      }
    });
  }
  document.querySelectorAll(".th-sort[data-sort-col]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const col = btn.getAttribute("data-sort-col");
      const sortEl = document.getElementById("sort");
      sortEl.value = sortEl.value === `${col}Asc` ? `${col}Desc` : `${col}Asc`;
      syncSortHeader(sortEl.value);
      renderTable();
    });
  });

  // Issue #145/#149：欄位設定。學校欄固定；桌面預設收合 focus（schedule 預設展開），
  // 手機（≤768px，含 375px）預設學校／期限／總成本／COE（schedule 預設收合、可手動勾選）。
  // 已存舊偏好（無 schedule）維持原樣不覆蓋。偏好存 localStorage（全站唯一例外），
  // 僅使用者實際修改後才寫入；恢復預設移除該鍵並回到裝置預設。
  const HOME_COLUMNS = ["school", "deadline", "schedule", "exam", "coe", "tuition", "living", "total", "hsp", "focus"];
  const COLUMNS_STORAGE_KEY = "mba-home-columns-v1";
  function defaultColumns() {
    return window.matchMedia("(max-width: 768px)").matches
      ? ["school", "deadline", "total", "coe"]
      : HOME_COLUMNS.filter((c) => c !== "focus");
  }
  function storedColumns() {
    try {
      const raw = window.localStorage.getItem(COLUMNS_STORAGE_KEY);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      if (!Array.isArray(parsed)) return null;
      const valid = parsed.filter((c) => HOME_COLUMNS.includes(c));
      if (!valid.includes("school")) valid.unshift("school");
      return valid.length ? valid : null;
    } catch {
      return null;
    }
  }
  function applyColumns(visible) {
    const table = document.getElementById("homeTable");
    if (table) {
      HOME_COLUMNS.forEach((col) => {
        table.classList.toggle(`hide-col-${col}`, col !== "school" && !visible.includes(col));
      });
    }
    document.querySelectorAll("[data-col-toggle]").forEach((box) => {
      box.checked = visible.includes(box.getAttribute("data-col-toggle"));
    });
  }
  (function initColumns() {
    const btn = document.getElementById("columnsBtn");
    const popover = document.getElementById("columnsPopover");
    if (!btn || !popover) return;
    applyColumns(storedColumns() || defaultColumns());
    const closePopover = () => {
      popover.hidden = true;
      btn.setAttribute("aria-expanded", "false");
    };
    btn.addEventListener("click", () => {
      const open = popover.hidden;
      popover.hidden = !open;
      btn.setAttribute("aria-expanded", open ? "true" : "false");
    });
    document.addEventListener("click", (e) => {
      if (!popover.hidden && !popover.contains(e.target) && e.target !== btn && !btn.contains(e.target)) {
        closePopover();
      }
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !popover.hidden) {
        closePopover();
        btn.focus();
      }
    });
    popover.querySelectorAll("[data-col-toggle]").forEach((box) => {
      box.addEventListener("change", () => {
        const visible = ["school"];
        popover.querySelectorAll("[data-col-toggle]").forEach((b) => {
          const col = b.getAttribute("data-col-toggle");
          if (col !== "school" && b.checked) visible.push(col);
        });
        applyColumns(visible);
        try {
          window.localStorage.setItem(COLUMNS_STORAGE_KEY, JSON.stringify(visible));
        } catch {}
      });
    });
    const resetColumnsBtn = document.getElementById("columnsResetBtn");
    if (resetColumnsBtn) {
      resetColumnsBtn.addEventListener("click", () => {
        try {
          window.localStorage.removeItem(COLUMNS_STORAGE_KEY);
        } catch {}
        applyColumns(defaultColumns());
      });
    }
  })();

  document.getElementById("tableBody").addEventListener("click", (e) => {
    const link = e.target.closest("a.source-link");
    if (link) {
      trackEvent("click_official_site", {
        school_id: link.getAttribute("data-school-id") || "",
        ui_lang: pageLang,
      });
    }
  });

  ["search", "lang", "status", "track", "exam", "designated", "coe", "interaction", "schedule", "sort"].forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.addEventListener("input", renderTable);
    el.addEventListener("change", renderTable);
  });

  document.getElementById("resetBtn").addEventListener("click", () => {
    document.getElementById("search").value = "";
    ["lang", "status", "track", "exam", "designated", "coe", "interaction", "schedule", "sort"].forEach((id) => {
      document.getElementById(id).value = id === "sort" ? "default" : "all";
    });
    renderTable();
  });

  async function init() {
    const dataVersion = document.documentElement.getAttribute("data-schools-hash") || "1";
    try {
      const res = await fetch(`/data/schools.json?v=${encodeURIComponent(dataVersion)}`);
      if (!res.ok) return;
      const payload = await res.json();
      schools = Array.isArray(payload.schools) ? payload.schools : [];
      try {
        const ires = await fetch(`/data/interaction.json?v=${encodeURIComponent(dataVersion)}`);
        if (ires.ok) {
          const idoc = await ires.json();
          (idoc.schools || []).forEach((e) => { if (e.schoolId) interactionById.set(e.schoolId, e); });
        }
      } catch {}
      try {
        const lres = await fetch(`/data/living_costs.json?v=${encodeURIComponent(dataVersion)}`);
        if (lres.ok) livingDoc = await lres.json();
      } catch {}
      // 保留 SSG 預先渲染的表格（零閃爍），僅更新即時倒數天數徽章
      refreshLiveUrgencyBadges();
    } catch (err) {
      console.error("Failed to hydrate schools.json:", err);
    }
  }

  init();
})();
