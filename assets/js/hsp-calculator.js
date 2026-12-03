/* HSP Points Calculator — Highly Skilled Professional Category 1(b) only.
   Pure client-side calculation: no data is sent or stored anywhere.
   Rules follow the ISA points table (see the notes section on the page). */
(function () {
  "use strict";

  function agePoints(age) {
    return age <= 29 ? 15 : age <= 34 ? 10 : age <= 39 ? 5 : 0;
  }

  function expPoints(years) {
    return years >= 10 ? 20 : years >= 7 ? 15 : years >= 5 ? 10 : years >= 3 ? 5 : 0;
  }

  /* Annual income points are banded by age at application (ISA table, Cat. 1-b). */
  function incomePoints(band, age) {
    if (band >= 1000) return 40;
    if (band >= 900) return 35;
    if (band >= 800) return 30;
    if (band >= 700) return age <= 39 ? 25 : 0;
    if (band >= 600) return age <= 39 ? 20 : 0;
    if (band >= 500) return age <= 34 ? 15 : 0;
    if (band >= 400) return age <= 29 ? 10 : 0;
    return 0;
  }

  /* input: {degree, jpDegree, designated, exp, age, income, jlpt, duration, diffField}
     school: {base, baseMax, designated} — for the "undecided" choice the caller
     passes {base: 25, baseMax: 25, designated: false} and after-state still
     assumes a Japanese program from this database. */
  function computeTotals(input, school, degreeBase) {
    var ageAfter = input.age + input.duration;
    var degreeAfter = Math.max(input.degree, degreeBase);
    var multi = input.degree >= 20 && input.diffField ? 5 : 0;
    var now = {
      degree: input.degree,
      exp: expPoints(input.exp),
      income: incomePoints(input.income, input.age),
      age: agePoints(input.age),
      jlpt: input.jlpt,
      jp: input.jpDegree ? 10 : 0,
      desig: input.jpDegree && input.designated ? 10 : 0,
      multi: 0
    };
    var after = {
      degree: degreeAfter,
      exp: expPoints(input.exp),
      income: incomePoints(input.income, ageAfter),
      age: agePoints(ageAfter),
      jlpt: input.jlpt,
      jp: 10,
      desig: (input.jpDegree && input.designated) || school.designated ? 10 : 0,
      multi: multi
    };
    function sum(o) {
      return o.degree + o.exp + o.income + o.age + o.jlpt + o.jp + o.desig + o.multi;
    }
    return { now: now, after: after, nowTotal: sum(now), afterTotal: sum(after), ageAfter: ageAfter };
  }

  function compute(input, school) {
    var lo = computeTotals(input, school, school.base);
    if (school.baseMax === school.base) {
      return { now: lo.now, after: lo.after, nowTotal: lo.nowTotal, afterTotal: lo.afterTotal, afterTotalMax: lo.afterTotal, afterDegreeMax: lo.after.degree, ageAfter: lo.ageAfter };
    }
    var hi = computeTotals(input, school, school.baseMax);
    return { now: lo.now, after: lo.after, nowTotal: lo.nowTotal, afterTotal: lo.afterTotal, afterTotalMax: hi.afterTotal, afterDegreeMax: hi.after.degree, ageAfter: lo.ageAfter };
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = { agePoints: agePoints, expPoints: expPoints, incomePoints: incomePoints, compute: compute };
  }

  if (typeof document === "undefined") return;
  var form = document.getElementById("hsp-form");
  if (!form) return;

  var isEn = document.documentElement.lang === "en";
  var S = isEn
    ? {
        rows: ["Education", "Work experience", "Annual income", "Age", "Japanese (JLPT)", "Japanese degree bonus", "MOJ designated school bonus", "Multiple degrees bonus"],
        total: "Total",
        reached80: "You already project to 80+ points — the 1-year PR fast track range.",
        reached70: function (gap) { return "You project to the 70-pt threshold (3-year PR fast track). Gap to 80 pts: " + gap + ". "; },
        below70: function (gap) { return "Gap to the 70-pt threshold: " + gap + " pts. "; },
        leverN2: "Earning JLPT N2 (+10) is one concrete way to close the gap.",
        leverN1: "Earning JLPT N1 (+15) is one concrete way to close the gap.",
        leverN1fromN2: "Going from JLPT N2 to N1 (+5) helps close the gap.",
        leverIncome: function (band, delta) { return "Reaching an annual income of JPY " + band + "M (+ " + delta + ") after graduation helps close the gap."; },
        leverMulti: "A second graduate degree in a different field (+5) helps close the gap.",
        leverExp: function (years, delta) { return "Reaching " + years + "+ years of relevant experience (+" + delta + ") helps close the gap."; },
        partial: " No single step closes it alone — combine the largest lever with the others listed in the table.",
        rangeNote: " (range reflects the 20–25 pt degree recognition uncertainty noted for this program)"
      }
    : {
        rows: ["學歷", "職歷", "年收", "年齡", "日語（JLPT）", "日本學位加分", "法務大臣指定校加分", "複數學位加分"],
        total: "總分",
        reached80: "試算結果已達 80 分以上——永住 1 年快速通道的範圍。",
        reached70: function (gap) { return "已達 70 分門檻（永住 3 年快速通道）；距離 80 分還差 " + gap + " 分。"; },
        below70: function (gap) { return "距離 70 分門檻還差 " + gap + " 分。"; },
        leverN2: "取得 JLPT N2（+10）是補上缺口的具體一步。",
        leverN1: "取得 JLPT N1（+15）是補上缺口的具體一步。",
        leverN1fromN2: "日語從 N2 提升到 N1（+5）有助於補上缺口。",
        leverIncome: function (band, delta) { return "畢業後年收達到 " + band + " 萬日圓（+" + delta + " 分）有助於補上缺口。"; },
        leverMulti: "再取得一個不同領域的碩士／博士學位（+5）有助於補上缺口。",
        leverExp: function (years, delta) { return "相關職歷累積到 " + years + " 年以上（+" + delta + " 分）有助於補上缺口。"; },
        partial: "單一步驟不足以補滿，建議搭配上表其他項目一起累積。",
        rangeNote: "（區間反映本學程學位認列 20／25 分的不確定性，詳見該校專頁說明）"
      };

  function el(id) { return document.getElementById(id); }

  function readInput() {
    var schoolSel = el("hsp-school");
    var opt = schoolSel.options[schoolSel.selectedIndex];
    var school = {
      base: parseInt(opt.getAttribute("data-base"), 10),
      baseMax: parseInt(opt.getAttribute("data-base-max"), 10),
      designated: opt.getAttribute("data-designated") === "yes",
      id: schoolSel.value
    };
    return {
      input: {
        degree: parseInt(el("hsp-degree").value, 10),
        jpDegree: el("hsp-jp").checked,
        designated: el("hsp-desig").checked,
        exp: parseInt(el("hsp-exp").value, 10),
        age: Math.min(65, Math.max(18, parseInt(el("hsp-age").value, 10) || 30)),
        income: parseInt(el("hsp-income").value, 10),
        jlpt: parseInt(el("hsp-jlpt").value, 10),
        duration: parseInt(el("hsp-duration").value, 10),
        diffField: el("hsp-diff").checked
      },
      school: school
    };
  }

  function suggestion(r, input) {
    var total = r.afterTotal;
    var target = total < 70 ? 70 : total < 80 ? 80 : null;
    var status = total >= 80 ? S.reached80 : total >= 70 ? S.reached70(80 - total) : S.below70(70 - total);
    if (!target) return status;
    var gap = target - total;
    var levers = [];
    if (input.jlpt === 0) {
      levers.push({ delta: 10, text: S.leverN2 });
      levers.push({ delta: 15, text: S.leverN1 });
    } else if (input.jlpt === 10) {
      levers.push({ delta: 5, text: S.leverN1fromN2 });
    }
    var bands = [0, 300, 400, 500, 600, 700, 800, 900, 1000];
    var idx = bands.indexOf(input.income);
    if (idx >= 0 && idx < bands.length - 1) {
      var d = incomePoints(bands[idx + 1], r.ageAfter) - incomePoints(input.income, r.ageAfter);
      if (d > 0) levers.push({ delta: d, text: S.leverIncome(bands[idx + 1], d) });
    }
    if (input.degree >= 20 && !input.diffField) levers.push({ delta: 5, text: S.leverMulti });
    var nextExp = { 0: 3, 3: 5, 5: 7, 7: 10 }[input.exp];
    if (nextExp) {
      var de = expPoints(nextExp) - expPoints(input.exp);
      if (de > 0) levers.push({ delta: de, text: S.leverExp(nextExp, de) });
    }
    if (!levers.length) return status;
    levers.sort(function (a, b) { return a.delta - b.delta; });
    var pick = null;
    for (var i = 0; i < levers.length; i++) {
      if (levers[i].delta >= gap) { pick = levers[i]; break; }
    }
    if (pick) return status + pick.text;
    return status + levers[levers.length - 1].text + S.partial;
  }

  function render() {
    var data = readInput();
    var input = data.input;
    var school = data.school;
    el("hsp-diff-row").style.display = input.degree >= 20 ? "" : "none";
    var r = compute(input, school);
    var keys = ["degree", "exp", "income", "age", "jlpt", "jp", "desig", "multi"];
    var rowsHtml = "";
    for (var i = 0; i < keys.length; i++) {
      var k = keys[i];
      var afterCell = r.after[k];
      if (k === "degree" && r.afterDegreeMax !== r.after.degree) {
        afterCell = r.after.degree + "–" + r.afterDegreeMax;
      }
      rowsHtml += "<tr><td>" + S.rows[i] + "</td><td>" + r.now[k] + "</td><td>" + afterCell + "</td></tr>";
    }
    var afterTotal = r.afterTotalMax !== r.afterTotal ? r.afterTotal + "–" + r.afterTotalMax : "" + r.afterTotal;
    rowsHtml += "<tr><td><strong>" + S.total + "</strong></td><td><strong>" + r.nowTotal + "</strong></td><td><strong>" + afterTotal + "</strong></td></tr>";
    el("hsp-rows").innerHTML = rowsHtml;
    el("hsp-status").textContent = suggestion(r, input) + (school.baseMax !== school.base ? S.rangeNote : "");
    el("hsp-warn").style.display = input.income === 0 ? "" : "none";
    el("hsp-age-note").textContent = isEn
      ? "Age at graduation used for the after column: " + r.ageAfter + "."
      : "「畢業後」欄位的年齡以 " + r.ageAfter + " 歲計算（目前年齡＋修業年限）。";
  }

  var params = new URLSearchParams(window.location.search);
  var pre = params.get("school");
  if (pre) {
    var sel = el("hsp-school");
    for (var i = 0; i < sel.options.length; i++) {
      if (sel.options[i].value === pre) { sel.selectedIndex = i; break; }
    }
  }
  form.addEventListener("input", render);
  form.addEventListener("change", render);
  render();
})();
