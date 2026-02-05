// ======================
// ユーザ検索フィルタ
// ======================
const q = document.getElementById("q");
const rows = Array.from(document.querySelectorAll("#userTable tbody .urow"));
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
