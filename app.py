import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict
import xml.etree.ElementTree as ET

import requests
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

# ----------------------------
# Paths / Templates
# ----------------------------
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "loan.db"
TEMPLATE_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"
templates = Jinja2Templates(directory=str(TEMPLATE_DIR))

# ----------------------------
# NDL endpoints
# ----------------------------
NDL_THUMB = "https://ndlsearch.ndl.go.jp/thumbnail/{isbn}.jpg"
NDL_OPENSEARCH = "https://ndlsearch.ndl.go.jp/api/opensearch"

app = FastAPI()
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ----------------------------
# Utilities
# ----------------------------
def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat(sep=" ")


def normalize_isbn13(raw: str) -> str:
    s = raw.strip().replace("-", "").replace(" ", "")
    digits = re.findall(r"\d", s)
    s = "".join(digits)
    if len(s) != 13:
        raise ValueError(f"ISBN-13(13桁)じゃない: {raw!r} -> {s!r}")
    return s


def db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn



# ----------------------------
# DB init
# ----------------------------
def init_db():
    conn = db()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY,
        name TEXT,
        created_at TEXT NOT NULL
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS books (
        isbn TEXT PRIMARY KEY,
        title TEXT,
        author TEXT,
        publisher TEXT,
        published TEXT,
        thumbnail_url TEXT,
        created_at TEXT NOT NULL
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS loans (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        isbn TEXT NOT NULL,
        user_id TEXT NOT NULL,
        borrowed_at TEXT NOT NULL,
        returned_at TEXT,
        FOREIGN KEY(isbn) REFERENCES books(isbn),
        FOREIGN KEY(user_id) REFERENCES users(id)
    )""")

    conn.commit()
    conn.close()


@app.on_event("startup")
def _startup():
    init_db()


# ----------------------------
# Users
# ----------------------------
def list_users():
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT id, name, created_at FROM users ORDER BY created_at DESC")
    rows = cur.fetchall()
    conn.close()
    return rows


def ensure_user(user_id: str):
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT id FROM users WHERE id = ?", (user_id,))
    if cur.fetchone() is None:
        cur.execute(
            "INSERT INTO users (id, name, created_at) VALUES (?, ?, ?)",
            (user_id, None, now_iso()),
        )
        conn.commit()
    conn.close()


# ----------------------------
# Books (NDL)
# ----------------------------
def ndl_thumbnail_exists(isbn13: str) -> bool:
    url = NDL_THUMB.format(isbn=isbn13)
    try:
        r = requests.get(url, timeout=10, allow_redirects=True)
        return r.status_code == 200 and r.headers.get("content-type", "").startswith("image/")
    except Exception:
        return False


def fetch_bib_from_ndl_opensearch(isbn13: str) -> Dict[str, Optional[str]]:
    """
    NDLサーチ OpenSearch は XML(RSS) が基本。
    feed/item から title/creator/publisher/date を拾う。
    取れない場合は None を返す。
    """
    params = {
        "isbn": isbn13,
        # これを付けると「国立国会図書館蔵書」寄りに絞れて安定しやすい
        "dpid": "iss-ndl-opac",
        "cnt": 1,
    }
    r = requests.get(NDL_OPENSEARCH, params=params, timeout=10)
    r.raise_for_status()

    root = ET.fromstring(r.text)

    # RSS(item) と DC 系のnamespace
    ns = {
        "dc": "http://purl.org/dc/elements/1.1/",
        "dcterms": "http://purl.org/dc/terms/",
    }

    item = root.find(".//item")
    if item is None:
        # たまに Atom 形式が混ざる可能性にも備えて保険
        ns_atom = {
            "atom": "http://www.w3.org/2005/Atom",
            "dc": "http://purl.org/dc/elements/1.1/",
            "dcterms": "http://purl.org/dc/terms/",
        }
        entry = root.find(".//atom:entry", ns_atom)
        if entry is None:
            return {"title": None, "author": None, "publisher": None, "published": None}

        def pick_atom(*paths):
            for p in paths:
                el = entry.find(p, ns_atom)
                if el is not None and (el.text or "").strip():
                    return el.text.strip()
            return None

        return {
            "title": pick_atom("atom:title", "dc:title"),
            "author": pick_atom("dc:creator"),
            "publisher": pick_atom("dc:publisher"),
            "published": pick_atom("dcterms:issued", "dc:date"),
        }

    def pick_item(*paths):
        for p in paths:
            el = item.find(p, ns) if ":" in p else item.find(p)
            if el is not None and (el.text or "").strip():
                return el.text.strip()
        return None

    # RSSでは <title> が一番入りやすい。なければ dc:title
    title = pick_item("title", "dc:title")
    author = pick_item("dc:creator")
    publisher = pick_item("dc:publisher")
    published = pick_item("dcterms:issued", "dc:date")

    return {"title": title, "author": author, "publisher": publisher, "published": published}


def ensure_book(isbn13: str):
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT isbn FROM books WHERE isbn = ?", (isbn13,))
    if cur.fetchone() is None:
        bib = fetch_bib_from_ndl_opensearch(isbn13)
        thumb_url = NDL_THUMB.format(isbn=isbn13) if ndl_thumbnail_exists(isbn13) else None
        cur.execute(
            """INSERT INTO books (isbn, title, author, publisher, published, thumbnail_url, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                isbn13,
                bib.get("title"),
                bib.get("author"),
                bib.get("publisher"),
                bib.get("published"),
                thumb_url,
                now_iso(),
            ),
        )
        conn.commit()
    conn.close()


# ----------------------------
# Loans
# ----------------------------
def get_open_loan(isbn13: str) -> Optional[sqlite3.Row]:
    conn = db()
    cur = conn.cursor()
    cur.execute(
        "SELECT * FROM loans WHERE isbn = ? AND returned_at IS NULL ORDER BY borrowed_at DESC LIMIT 1",
        (isbn13,),
    )
    row = cur.fetchone()
    conn.close()
    return row


def checkout(isbn13: str, user_id: str):
    if get_open_loan(isbn13) is not None:
        raise RuntimeError("この本はすでに貸出中です（返却してください）")
    conn = db()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO loans (isbn, user_id, borrowed_at, returned_at) VALUES (?, ?, ?, NULL)",
        (isbn13, user_id, now_iso()),
    )
    conn.commit()
    conn.close()


def checkin(isbn13: str):
    row = get_open_loan(isbn13)
    if row is None:
        raise RuntimeError("この本は貸出中ではありません（返却対象が見つからない）")
    conn = db()
    cur = conn.cursor()
    cur.execute("UPDATE loans SET returned_at = ? WHERE id = ?", (now_iso(), row["id"]))
    conn.commit()
    conn.close()


def list_status(limit: int = 50):
    conn = db()
    cur = conn.cursor()
    cur.execute("""
        SELECT l.id, l.isbn, b.title, b.author, b.publisher, b.published, b.thumbnail_url,
               l.user_id, l.borrowed_at, l.returned_at
        FROM loans l
        LEFT JOIN books b ON b.isbn = l.isbn
        ORDER BY l.borrowed_at DESC
        LIMIT ?
    """, (limit,))
    rows = cur.fetchall()
    conn.close()
    return rows


# ----------------------------
# Routes
# ----------------------------
@app.get("/", response_class=HTMLResponse)
def index(request: Request, msg: str = ""):
    rows = list_status()
    users = list_users()
    return templates.TemplateResponse(
        "index.html",
        {"request": request, "msg": msg, "rows": rows, "users": users},
    )


@app.post("/scan")
def scan(user_id: str = Form(...), isbn_raw: str = Form(...)):
    try:
        user_id = user_id.strip()
        if not user_id:
            raise ValueError("ユーザが未選択です")

        # 登録済みユーザ運用が理想だが、保険で存在しなければ作成しておく
        ensure_user(user_id)

        isbn13 = normalize_isbn13(isbn_raw)

        # 本がDBに無ければ、NDLから書誌を引いて登録（ネットワーク不調時は例外になる）
        ensure_book(isbn13)

        open_loan = get_open_loan(isbn13)
        if open_loan is None:
            checkout(isbn13, user_id)
            msg = f"貸出しました: {isbn13} / user={user_id}"
        else:
            checkin(isbn13)
            msg = f"返却しました: {isbn13}"

        return RedirectResponse(url=f"/?msg={requests.utils.quote(msg)}", status_code=303)

    except Exception as e:
        return RedirectResponse(
            url=f"/?msg={requests.utils.quote('エラー: ' + str(e))}",
            status_code=303,
        )


@app.get("/users", response_class=HTMLResponse)
def users_page(request: Request, msg: str = ""):
    users = list_users()
    return templates.TemplateResponse(
        "users.html",
        {"request": request, "users": users, "msg": msg},
    )


@app.post("/users/create")
def users_create(user_id: str = Form(...), name: str = Form("")):
    try:
        user_id = user_id.strip()
        name = name.strip() if name else None

        if not user_id:
            raise ValueError("ユーザIDが空です")
        if not re.fullmatch(r"[A-Za-z0-9_\-]{1,32}", user_id):
            raise ValueError("ユーザIDは英数字と _- のみ、1〜32文字にしてください")

        conn = db()
        cur = conn.cursor()
        cur.execute("SELECT id FROM users WHERE id = ?", (user_id,))
        if cur.fetchone() is not None:
            conn.close()
            raise ValueError("そのユーザIDは既に存在します")

        cur.execute(
            "INSERT INTO users (id, name, created_at) VALUES (?, ?, ?)",
            (user_id, name, now_iso()),
        )
        conn.commit()
        conn.close()

        return RedirectResponse(
            url="/users?msg=" + requests.utils.quote("登録しました"),
            status_code=303,
        )

    except Exception as e:
        return RedirectResponse(
            url="/users?msg=" + requests.utils.quote("エラー: " + str(e)),
            status_code=303,
        )

@app.post("/admin/reset_loans")
def admin_reset_loans():
    try:
        conn = db()
        cur = conn.cursor()
        cur.execute("DELETE FROM loans")
        conn.commit()
        conn.close()
        return RedirectResponse(url="/?msg=" + requests.utils.quote("貸出履歴をリセットしました"), status_code=303)
    except Exception as e:
        return RedirectResponse(url="/?msg=" + requests.utils.quote("エラー: " + str(e)), status_code=303)


@app.post("/users/delete")
def users_delete(user_id: str = Form(...)):
    try:
        user_id = user_id.strip()
        if not user_id:
            raise ValueError("ユーザIDが空です")

        conn = db()
        cur = conn.cursor()

        # まずユーザの貸出履歴を削除（returned/unreturned 両方）
        cur.execute("DELETE FROM loans WHERE user_id = ?", (user_id,))

        # その後ユーザ削除
        cur.execute("DELETE FROM users WHERE id = ?", (user_id,))
        if cur.rowcount == 0:
            raise ValueError("そのユーザIDは存在しません")

        conn.commit()
        conn.close()

        return RedirectResponse(url="/users?msg=" + requests.utils.quote("ユーザを削除しました（履歴も削除）"), status_code=303)

    except Exception as e:
        return RedirectResponse(url="/users?msg=" + requests.utils.quote("エラー: " + str(e)), status_code=303)
