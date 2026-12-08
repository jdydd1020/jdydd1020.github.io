"use strict";
const progressKey = "aekb.foundation.v1";
function loadProgress() {
  try {
    const value = JSON.parse(localStorage.getItem(progressKey));
    return value && typeof value === "object" && !Array.isArray(value) ? value : {};
  } catch { return {}; }
}
const progress = loadProgress();
const quiz = document.querySelector("[data-quiz]");
if (quiz) {
  quiz.querySelectorAll("button[data-feedback]").forEach(button => {
    button.addEventListener("click", () => {
      const passed = button.dataset.correct === "yes";
      quiz.querySelector("[role=status]").textContent = (passed ? "答对了。" : "再想一想。") + button.dataset.feedback;
      if (passed && quiz.dataset.station) {
        progress[quiz.dataset.station] = new Date().toISOString();
        try { localStorage.setItem(progressKey, JSON.stringify(progress)); } catch { /* Practice still works in memory. */ }
      }
    });
  });
}
const recallButton = document.querySelector("[data-recalled]");
if (recallButton && progress[recallButton.dataset.recalled]) {
  recallButton.hidden = false;
  recallButton.addEventListener("click", () => {
    progress[recallButton.dataset.recalled] = new Date().toISOString();
    const status = document.querySelector("[data-recall-status]");
    try {
      localStorage.setItem(progressKey, JSON.stringify(progress));
      status.textContent = "今天已完成回想，回到学习路线可以查看剩余练习。";
    } catch { status.textContent = "已完成本次回想，浏览器未能保存进度。"; }
    recallButton.disabled = true;
  });
}
const resume = document.querySelector("[data-resume]");
if (resume) {
  const links = [...document.querySelectorAll("[data-station-link]")];
  const next = links.find(link => !progress[link.dataset.stationLink]);
  const today = new Date();
  const due = links.filter(link => progress[link.dataset.stationLink] &&
    new Date(progress[link.dataset.stationLink]).toDateString() !== today.toDateString());
  resume.href = next ? next.href : due.length ? due[0].href + "#recall" : "/decide/";
  resume.textContent = next ? "开始第 " + next.dataset.stationLink + " 站" : due.length ? "复习第 " + due[0].dataset.stationLink + " 站" : "用案例检验理解";
  document.querySelector("[data-progress]").textContent = "此浏览器已答对 " + links.filter(link => progress[link.dataset.stationLink]).length + " / " + links.length + " 站。";
  due.forEach(link => { const a = document.createElement("a"); a.href=link.href+"#recall"; a.textContent="隔天回想 · 第 "+link.dataset.stationLink+" 站"; document.querySelector("[data-due]").append(a); });
}
const evidence = document.querySelector("[data-evidence]");
if (evidence) {
  const result = evidence.querySelector("[role=status]");
  function summarize() {
    const checks = [...evidence.querySelectorAll("input")];
    const missing = checks.filter(box => !box.checked);
    result.replaceChildren();
    const add = (label, value) => {
      const p = document.createElement("p"), b = document.createElement("strong");
      b.textContent = label + "　"; p.append(b, value); result.append(p);
    };
    add("目前能判断什么", missing.length ? evidence.dataset.partial : evidence.dataset.ready);
    if (missing.length) {
      add("优先补证", missing.map(box => box.dataset.next).join("　"));
    } else { add("下一步", evidence.dataset.next); }
    add("适用边界", evidence.dataset.limit);
  }
  evidence.addEventListener("change", summarize);
  summarize();
}

