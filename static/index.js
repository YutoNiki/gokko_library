// ======================
// ユーザ選択を記憶
// ======================
const userSel = document.getElementById("user_id");
const USER_KEY = "gokko_user_id";

if (userSel) {
  const saved = localStorage.getItem(USER_KEY);
  if (saved) userSel.value = saved;

  userSel.addEventListener("change", () => {
    localStorage.setItem(USER_KEY, userSel.value || "");
    document.getElementById("isbn")?.focus();
  });
}

// ======================
// ISBN 13桁で自動送信
// ======================
const isbnEl = document.getElementById("isbn");
const formEl = document.getElementById("scanForm");

// 全角数字を半角に変換
function toHalfWidth(s) {
  return (s || "").replace(/[０-９]/g, (c) =>
    String.fromCharCode(c.charCodeAt(0) - 0xFEE0)
  );
}

// 数字のみ抽出
function normalizeDigits(s) {
  return toHalfWidth(s).replace(/[^0-9]/g, "");
}

function tryAutoSubmit() {
  if (!isbnEl || !formEl) return;

  const userId = (userSel?.value || "").trim();
  if (!userId) return;

  const digits = normalizeDigits(isbnEl.value);
  if (digits.length === 13) {
    isbnEl.value = digits;
    if (formEl.dataset.submitting === "1") return;
    formEl.dataset.submitting = "1";
    formEl.submit();
  }
}

// 入力時に全角→半角変換
isbnEl?.addEventListener("input", () => {
  const pos = isbnEl.selectionStart;
  const converted = toHalfWidth(isbnEl.value);
  if (isbnEl.value !== converted) {
    isbnEl.value = converted;
    isbnEl.setSelectionRange(pos, pos);
  }
  tryAutoSubmit();
});

isbnEl?.addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    e.preventDefault();
    tryAutoSubmit();
  }
});

// ======================
// クリアボタン
// ======================
document.getElementById("clearIsbn")?.addEventListener("click", () => {
  if (isbnEl) {
    isbnEl.value = "";
    formEl.dataset.submitting = "0";
    isbnEl.focus();
  }
});

// ======================
// 履歴検索フィルタ
// ======================
const q = document.getElementById("q");
const rows = Array.from(document.querySelectorAll("#historyTable tbody .rowItem"));
const count = document.getElementById("count");

function updateCount(n) {
  if (count) count.textContent = `表示: ${n}/${rows.length}`;
}

updateCount(rows.length);

q?.addEventListener("input", () => {
  const needle = (q.value || "").trim().toLowerCase();
  let shown = 0;

  for (const r of rows) {
    const t = r.innerText.toLowerCase();
    const ok = needle === "" || t.includes(needle);
    r.style.display = ok ? "" : "none";
    if (ok) shown++;
  }

  updateCount(shown);
});

// ======================
// 初期フォーカス
// ======================
window.addEventListener("load", () => {
  isbnEl?.focus();
  if (formEl) formEl.dataset.submitting = "0";
});
