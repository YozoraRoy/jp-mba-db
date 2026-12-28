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
      dlHsp: "HSP Academic Pts",
      dlFocus: "Competition & Core Focus",
      badgeInteractionHigh: "Interaction: High",
      badgeInteractionMedium: "Interaction: Medium",
      badgeInteractionLow: "Interaction: Low",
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
      dlHsp: "HSP 學歷分 (含指定校)",
      dlFocus: "估計倍率與核心課程",
      badgeInteractionHigh: "互動：高",
      badgeInteractionMedium: "互動：中",
      badgeInteractionLow: "互動：低",
    },
  }[pageLang];

  let schools = [];
  let interactionById = new Map();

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
      if (q) {
        const en = s.en || {};
        const hay = [
          s.name, s.meta, s.deadline, s.examText, s.coeText, s.focus,
          en.name, en.meta, en.deadline, en.examText, en.coeText, en.focus,
        ].join(" ").toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    if (sort === "deadlineAsc") filtered.sort((a, b) => getUrgencyInfo(a).daysLeft - getUrgencyInfo(b).daysLeft);
    if (sort === "tuitionAsc") filtered.sort((a, b) => (a.tuitionNum || 0) - (b.tuitionNum || 0));
    if (sort === "tuitionDesc") filtered.sort((a, b) => (b.tuitionNum || 0) - (a.tuitionNum || 0));
    if (sort === "hspDesc") filtered.sort((a, b) => (b.hspMax || 0) - (a.hspMax || 0));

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

      return `
        <tr data-school-id="${escapeHtml(s.id || "")}">
          <td data-label="${escapeHtml(LABELS.dlSchool)}">
            <div class="school-name">${nameHtml}</div>
            <div class="school-meta">${escapeHtml(getField(s, "meta"))}</div>
            ${sourceLinkHtml}
          </td>
          <td data-label="${escapeHtml(LABELS.dlDeadline)}">${statusBadge}${urgencyBadge}<div style="margin-top:4px;">${escapeHtml(getField(s, "deadline"))}</div></td>
          <td data-label="${escapeHtml(LABELS.dlExam)}">${workingBadge}${generalBadge}<div style="margin-top:4px;">${escapeHtml(getField(s, "examText"))}</div></td>
          <td data-label="${escapeHtml(LABELS.dlCoe)}">${coeBadge}<div style="margin-top:4px;">${escapeHtml(getField(s, "coeText"))}</div></td>
          <td data-label="${escapeHtml(LABELS.dlTuition)}"><strong>${escapeHtml(getField(s, "tuitionText"))}</strong></td>
          <td data-label="${escapeHtml(LABELS.dlHsp)}">${desigBadge}<div style="margin-top:4px;font-size:0.8rem;">${escapeHtml(getField(s, "hspDetail"))}</div></td>
          <td data-label="${escapeHtml(LABELS.dlFocus)}">
            <div style="font-weight:600;color:#334155;">${LABELS.ratioPrefix}${escapeHtml(getField(s, "ratio"))}</div>
            <div style="margin-top:4px;font-size:0.8rem;color:#475569;">${escapeHtml(getField(s, "focus"))}</div>${intBadge}
          </td>
        </tr>
      `;
    }).join("");
  }

  document.getElementById("tableBody").addEventListener("click", (e) => {
    const link = e.target.closest("a.source-link");
    if (link) {
      trackEvent("click_official_site", {
        school_id: link.getAttribute("data-school-id") || "",
        ui_lang: pageLang,
      });
    }
  });

  ["search", "lang", "status", "track", "exam", "designated", "coe", "interaction", "sort"].forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.addEventListener("input", renderTable);
    el.addEventListener("change", renderTable);
  });

  document.getElementById("resetBtn").addEventListener("click", () => {
    document.getElementById("search").value = "";
    ["lang", "status", "track", "exam", "designated", "coe", "interaction", "sort"].forEach((id) => {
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
      // 保留 SSG 預先渲染的表格（零閃爍），僅更新即時倒數天數徽章
      refreshLiveUrgencyBadges();
    } catch (err) {
      console.error("Failed to hydrate schools.json:", err);
    }
  }

  init();
})();
