# ごっこ図書館 貸出管理システム

ISBNバーコードをスキャンして本の貸出・返却を管理するシンプルなWebアプリケーションです。

## 機能

- 📚 **ISBN自動処理** - 13桁のISBNコードを入力すると自動で貸出/返却を処理
- 🔍 **書誌情報自動取得** - 国立国会図書館（NDL）のAPIから書籍情報とサムネイルを取得
- 👥 **ユーザー管理** - ユーザーの登録・削除
- 🔎 **履歴検索** - タイトル、著者、ISBN、ユーザーで絞り込み
- 🔢 **全角→半角変換** - 全角数字での入力も自動で半角に変換

## スクリーンショット

| 貸出管理画面 | ユーザー管理画面 |
|:---:|:---:|
| ISBNスキャン＆履歴一覧 | ユーザー登録・削除 |

## セットアップ

### 1. リポジトリをクローン

```bash
git clone <repository-url>
cd gokko_library
```

### 2. 仮想環境を作成・有効化

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS/Linux
source .venv/bin/activate
```

### 3. 依存パッケージをインストール

```bash
pip install fastapi uvicorn jinja2 requests python-multipart
```

### 4. サーバーを起動

```bash
uvicorn app:app --reload --host 127.0.0.1 --port 8000
```

### 5. ブラウザでアクセス

```
http://127.0.0.1:8000
```

## 使い方

### 貸出

1. ユーザーを選択
2. ISBNコード（13桁）を入力またはバーコードスキャン
3. 13桁入力で自動送信 → 貸出処理

### 返却

- 貸出中の本のISBNを再度スキャンすると**自動で返却**になります

### ユーザー管理

- 画面右上の「ユーザ管理」からユーザーの追加・削除ができます
- ユーザーを削除すると、そのユーザーの貸出履歴も削除されます

## ファイル構成

```
gokko_library/
├── app.py                 # FastAPI メインアプリケーション
├── loan.db                # SQLite データベース（自動生成）
├── static/
│   ├── style.css          # 共通スタイル
│   ├── index.js           # 貸出管理画面用スクリプト
│   └── users.js           # ユーザー管理画面用スクリプト
├── templates/
│   ├── index.html         # 貸出管理画面
│   └── users.html         # ユーザー管理画面
└── README.md
```

## 技術スタック

- **バックエンド**: [FastAPI](https://fastapi.tiangolo.com/) (Python)
- **データベース**: SQLite
- **テンプレート**: Jinja2
- **書誌情報API**: [国立国会図書館サーチ OpenSearch](https://ndlsearch.ndl.go.jp/help/api)

## API エンドポイント

| メソッド | パス | 説明 |
|----------|------|------|
| GET | `/` | 貸出管理画面 |
| POST | `/scan` | ISBN処理（貸出/返却） |
| GET | `/users` | ユーザー管理画面 |
| POST | `/users/create` | ユーザー作成 |
| POST | `/users/delete` | ユーザー削除 |
| POST | `/admin/reset_loans` | 貸出履歴リセット |

## データベース構造

### users テーブル
| カラム | 型 | 説明 |
|--------|------|------|
| id | TEXT | ユーザーID（主キー） |
| name | TEXT | 名前（任意） |
| created_at | TEXT | 作成日時 |

### books テーブル
| カラム | 型 | 説明 |
|--------|------|------|
| isbn | TEXT | ISBN-13（主キー） |
| title | TEXT | タイトル |
| author | TEXT | 著者 |
| publisher | TEXT | 出版社 |
| published | TEXT | 出版日 |
| thumbnail_url | TEXT | サムネイルURL |
| created_at | TEXT | 作成日時 |

### loans テーブル
| カラム | 型 | 説明 |
|--------|------|------|
| id | INTEGER | ID（主キー、自動採番） |
| isbn | TEXT | ISBN（外部キー） |
| user_id | TEXT | ユーザーID（外部キー） |
| borrowed_at | TEXT | 貸出日時 |
| returned_at | TEXT | 返却日時（NULLなら貸出中） |

## ライセンス

MIT License
