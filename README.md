# 毛糸在庫管理アプリ

Webカメラでバーコードをスキャンし、毛糸の在庫を Google Spreadsheet で管理するアプリです。

## ファイル構成

```
yarn-inventory/
├── index.html          フロントエンド（カメラ・フォーム・一覧）
├── app.py              Flask バックエンド（ポート 5000）
├── requirements.txt    Python 依存パッケージ
├── .env                スプレッドシート ID の設定ファイル
├── credentials.json    サービスアカウントキー（自分で配置）
└── README.md           このファイル
```

---

## セットアップ手順

### 1. Python 環境の準備

Python 3.8 以上が必要です。

```bash
cd yarn-inventory
pip install -r requirements.txt
```

---

### 2. Google Cloud の設定

#### 2-1. プロジェクト作成・API 有効化

1. [Google Cloud Console](https://console.cloud.google.com/) を開く
2. 新しいプロジェクトを作成（または既存を選択）
3. 左メニュー → **APIとサービス** → **ライブラリ**
4. 「Google Sheets API」を検索して **有効化**

#### 2-2. サービスアカウントの作成

1. 左メニュー → **APIとサービス** → **認証情報**
2. **認証情報を作成** → **サービスアカウント**
3. 適当な名前（例：`yarn-inventory`）を入力して **作成**
4. ロールは「編集者」を選択して **続行** → **完了**
5. 作成したサービスアカウントをクリック
6. **キー** タブ → **鍵を追加** → **新しい鍵を作成** → **JSON**
7. ダウンロードされた JSON ファイルを `credentials.json` にリネームして、このフォルダに配置

#### 2-3. スプレッドシートの作成と共有

1. [Google スプレッドシート](https://sheets.google.com/) で新しいスプレッドシートを作成
2. URL から **スプレッドシート ID** をコピーする
   - 例：`https://docs.google.com/spreadsheets/d/`**`1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms`**`/edit`
3. スプレッドシートの **共有** ボタンをクリック
4. `credentials.json` 内の `client_email` の値（メールアドレス形式）を入力して **編集者** 権限で共有

---

### 3. 環境変数の設定

`.env` ファイルを開き、スプレッドシート ID を記入する：

```
SPREADSHEET_ID=1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms
```

---

### 4. アプリの起動

```bash
python app.py
```

ブラウザで以下を開く：

```
http://localhost:5000
```

---

## 使い方

1. **カメラ起動** ボタンをクリックしてカメラを有効化
2. バーコードにカメラを向けると自動でスキャン
3. Open Food Facts で商品名が見つかれば自動入力（毛糸は手動入力）
4. 色・重量・数量・メモを入力して **登録する**
5. Google Spreadsheet の「在庫」シートにリアルタイムで追記される
6. **在庫一覧** で登録データを確認・削除できる

---

## 注意事項

- カメラへのアクセスには **HTTPS または localhost** が必要です（ブラウザのセキュリティ制限）
- Open Food Facts は食品データベースのため、毛糸の情報は取得できないことがほとんどです。その場合は手動入力してください
- `credentials.json` は機密情報です。Git リポジトリには含めないよう `.gitignore` に追加してください

```
# .gitignore に追加推奨
credentials.json
.env
```
