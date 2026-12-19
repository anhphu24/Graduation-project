# Food Rescue バックエンド

## プロジェクト概要・開発目的

Food Rescue は、食品ロスの削減を目的とする卒業制作です。利用者が店舗の商品を探し、レシピに必要な食材セットを選び、対象商品を購入する際に割引クーポンを利用する仕組みを設計しています。このリポジトリは Django と PostgreSQL によるバックエンドを管理します。[React フロントエンド](https://github.com/anhphu24/food-rescue-frontend) は独立したリポジトリです。

`master` は開発・結合確認用のブランチです。正式版の既定ブランチ `main` への反映は、Project Owner が承認する Pull Request を通じて行います。

## システム概要・主な機能

- アカウント、店舗・スタッフ権限、商品・在庫ロット、レシピ・食材セット、クーポンのデータモデル
- Django Admin、既存のクーポン発行・利用記録サービス、重複利用を防ぐデータベース制約とトランザクション
- セッション認証、利用者登録、本人のプロフィール参照・更新 API
- 店舗・商品・在庫ロットの参照と、権限に応じた登録・更新 API
- 承認済みレシピの検索・食材の在庫照合、保存済みレシピと食材セットの API
- 任意設定の Gemini API による承認済みレシピの推薦順位付けと、店舗管理者・編集者向けの非公開レシピ下書き生成
- クーポン条件の公開・管理、利用者自身のクーポンの取得・発行 API
- 食材セット作成とクーポン発行を一つの PostgreSQL トランザクションで行う取得 API（同一内容の再送は既存結果を返す）
- 店舗スタッフ向けのクーポン照合と、確認した購入商品・数量・税込販売価格に基づく利用記録 API
- ロット別の時間帯割引価格、レジ確定時の価格再検証、実購入数量の一回限りの在庫減算と在庫移動監査
- 管理者による時間帯設定と、管理者・編集者による理由付き在庫調整 API
- 確認済み購入記録から食品ロス削減量、CO₂削減量、関連売上高を集計する店舗ダッシュボード API
- 開発環境用 OpenAPI スキーマ `/api/schema/` と Swagger UI `/api/docs/`

クーポン利用時の購入対象はレジ担当者が手動で確認します。対象商品と必要数量はクーポン条件から判定し、割引額は発行時の条件と確認済みの税込販売価格から円単位で計算します。発行時に在庫を確保・減算しません。公開レシピは内容確認後に Django Admin で承認し、保存済みの編集レシピと AI レシピを扱います。AI を設定した場合、承認済みレシピを店舗在庫に基づいて推薦し、管理者・編集者が非公開の下書きを生成できます。AI を利用できない場合は承認済みレシピにフォールバックします。POS 連携、オンライン決済、注文・予約機能は対象外です。独立した React フロントエンドは REST API を利用します。

時間帯割引は現在の税込販売価格を基準に在庫ロット単位で先に計算し、その後で発行時に保存したクーポン条件を適用します。レジ確定時にはサーバーが現物ロット・数量・有効単価を再検証し、成功した購入数量だけを一度減算します。旧画面の購入確認形式と在庫ロット更新 API は移行期間中も利用でき、数量の変更は在庫移動に記録します。追加 migration は専用 PostgreSQL テスト DB で検証し、既存の永続 DB には別途承認なく適用しません。

## 使用技術

| 技術 | ローカル環境で確認したバージョン |
| --- | --- |
| Python | 3.13.3 |
| Django | 5.2.19 |
| PostgreSQL | 19.0（CI は 16） |
| psycopg | 3.3.9 |
| Django REST Framework | 3.17.2 |
| drf-spectacular | 0.30.0 |
| django-anymail | 15.2 |

Python の依存関係は `requirements.txt` に固定しています。

## システム構成・ディレクトリ構成

```text
accounts/             利用者プロフィール、認証関連モデル・サービス
stores/               チェーン、店舗、スタッフ権限・設定
catalog/              商品マスター、画像、店舗別在庫ロット
recipes/              レシピ、食材セット、手順、保存済みレシピ
coupons/              クーポン、対象商品、レジ確認・利用記録
api/                  認証、店舗・商品・在庫、レシピ、クーポン、ダッシュボード API とテスト
config/               Django 設定、URL、ASGI、WSGI
docs/                 業務要件、API 契約、データベース・学術設計書
scripts/              データベース確認と CI 用スクリプト
.github/workflows/     バックエンドの CI 設定
manage.py              Django 管理コマンド
requirements.txt       Python 依存関係
.env.example           環境変数の記入例
```

## データベース構成

PostgreSQL を使用します。5 つの Django アプリにあるドメインモデルと Django 標準の `auth.User` を利用し、認証テーブルを重複作成しません。完成版の[テーブル設計書](docs/テーブル設計書/26_テーブル設計書.xlsx)は 24 テーブルを定義しています。新しいモデルと migration は、既存データを保持するため段階的に追加しています。旧データの必須項目は不明な値を補わず `NULL` を維持し、新規作成時に必要な項目を検証します。未確認の既存レシピは非公開のままとし、公開可否は `Recipe.is_customer_approved` で管理します。メールアドレスが空ではない利用者には、大文字と小文字を区別しない一意性を PostgreSQL で適用します。既存の利用者データベースには、内容と移行値を確認せず migration を適用しないでください。

データベース名、ローカル開発用ロール、初期化手順は[データベース資料](docs/database/README.md)を参照してください。クーポン取得時に在庫を確保・減算しません。

## 開発環境・環境変数

開発用設定は `config.settings_greenfield`、URL 設定は `config.urls_greenfield` です。接続先はローカルの指定された PostgreSQL 開発データベースに制限されています。フロントエンド統合には既存のアプリケーション DB と分離した `food_rescue_integration_dev` を使用します。`.env.example` をコピーしたリポジトリ直下の `.env` は Django 起動時に自動で読み込まれます。既に設定されたプロセス環境変数が優先されます。`.env.integration.local` は設定の自動読み込み対象に含めず、そのまま保持します。両ローカルファイルは Git の対象外です。実際のパスワードや秘密鍵を Git に登録しないでください。

Windows PowerShell でこのリポジトリのルートから設定します。PostgreSQL のパスワードはユーザー専用の `%APPDATA%\postgresql\pgpass.conf` または一時的な環境変数で管理してください。

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:FOOD_RESCUE_DB_TARGET = 'integration_dev'
$env:FOOD_RESCUE_PG_NAME = 'food_rescue_integration_dev'
$env:FOOD_RESCUE_PG_HOST = 'localhost'
$env:FOOD_RESCUE_PG_PORT = '5432'
$env:FOOD_RESCUE_PG_USER = 'food_rescue_dev'
```

`DJANGO_SECRET_KEY`、`DJANGO_DEBUG`、`DJANGO_ALLOWED_HOSTS` も環境に応じて設定します。値とその他の変数は `.env.example` を参照してください。

AI を利用する場合、運用者が無料枠とモデルへのアクセスを確認した上で、Git 管理外の `.env` に `FOOD_RESCUE_AI_PROVIDER=gemini`、`FOOD_RESCUE_AI_MODEL=gemini-3.5-flash-lite`、`GEMINI_API_KEY` を設定します。鍵を変更した後は Django を再起動します。`FOOD_RESCUE_AI_TIMEOUT_SECONDS` は 1～30 秒です。鍵が空の場合は外部リクエストを送信しません。AI への入力は店舗の公開商品・価格・期限と承認済みレシピ候補に限定し、利用者の個人情報を送信しません。生成した下書きは構造と商品参照を検証しますが、食品安全性や内容の妥当性を自動保証しません。Django Admin の担当者が確認してから公開します。連続した同一生成依頼はローカルキャッシュで抑制します。複数サーバープロセス間での重複防止は保証していません。

利用者向けのレシピ更新は、在庫に合う既存の承認済みレシピを順位付けする処理であり、新しいレシピの生成ではありません。管理者・編集者向けの非公開下書き生成は別の API です。Gemini が HTTP エラーを返した場合は処理種別と HTTP 状態コードのみをサーバーログに記録し、API キーや送信内容は記録しません。

レシピ探索は、設定時に Tavily Search API の基本検索を利用し、店舗で販売可能な期限接近食材から日本語・英語の資料候補を探します。各検索は最大４件、１回の操作は最大２検索、結果は10分間キャッシュします。取得するのは出典名、URL と短い検索抜粋で、本文全体や画像は取得・転載しません。候補は料理内容、使用食材、利用許諾が未確認であり、食材セットやクーポンには直接つなぎません。Tavily が未設定・停止中・結果なしの場合は Wikibooks の資料候補に切り替え、承認済みレシピの推薦も維持します。Google の公開料金表では `gemini-3.5-flash-lite` の Free Tier に Google Search grounding は含まれないため、有効にしていません。

Tavily を利用する場合、無料プランを確認してから Git 管理外の `.env` に `FOOD_RESCUE_SEARCH_PROVIDER=tavily` と `TAVILY_API_KEY` を設定し、Django を再起動します。`FOOD_RESCUE_SEARCH_TIMEOUT_SECONDS` の既定値は８秒です。[Tavily の料金案内](https://www.tavily.com/pricing)では無料プランは月1,000クレジット、[基本検索の仕様](https://docs.tavily.com/documentation/api-reference/endpoint/search)では１検索につき１クレジットです。実際のアカウントの残量・課金設定は運用者が確認してください。検索結果のURLと抜粋を Gemini に渡して作る下書きは、出典の題名・URL・元の料理名をサーバー側で記録します。利用許諾は検索結果から推定せず、担当者が確認・記録するまで公開できません。検索結果やAIの調理内容は未審査です。

2026年12月7日、プロジェクト責任者が確認した無料枠で、統合用 PostgreSQL に対する管理者の認証・CSRF 保護付き API から Tavily の基本検索を２回、Gemini の下書き生成を１回だけ検証しました。両サービスは HTTP 200、Django は HTTP 201 を返しました。作成されたレシピ15は出典付きの非公開下書きで、公開 API は 404 を返し、クーポン・在庫には変更がありませんでした。出典ページの利用許諾と調理内容の妥当性は担当者の確認が必要です。C04 のブラウザ表示は外部検索応答を差し替えて検証しており、Tavily の実結果をブラウザで表示する追加検証は行っていません。以後の実リクエストは改めて承認を受けてください。

2026年12月7日、統合用 PostgreSQL 上で管理者のセッション認証と CSRF 保護を使用し、`POST /api/v1/branches/2/recipes/ai/drafts` から Gemini への実リクエストを１回検証しました。Gemini は HTTP 200、Django は HTTP 201 を返し、生成されたレシピは `source=ai`、生成日時あり、未承認の下書きとして保存されました。材料と調理手順を Django Admin で確認でき、公開レシピ API からは参照できません。内容の安全性と品質は公開前に担当者が確認してください。

店舗ダッシュボードの「推定CO₂削減量」は実測値ではなく推計値です。[消費者庁の2024年度推計（2026年6月30日公表）](https://www.caa.go.jp/notice/assets/consumer_education_cms201_260630_03.pdf)には、食品ロス461万トン、温室効果ガス排出量978万t-CO₂と記載されています。978÷461≒2.1215を小数第2位で丸め、デモ用チェーンの初期係数を **2.12 kg-CO₂/kg** とします。表示単位は原資料の `t-CO₂` を重量比のまま kg に換算した `kg-CO₂` です。これは全国平均から導いた参考係数で、個々の購入による実際の排出回避量を測定・証明するものではありません。

係数は `Chain.co2_factor_kg_per_kg` に保存し、Django Admin で変更できます。レジ担当者が確認した対象商品の重量（kg）に係数を乗じ、クーポン利用時の係数と商品重量を記録します。後から係数や商品マスターを変更しても過去の推計値は変わりません。係数がない食品ロス削減対象商品の購入記録を含む場合は合計 CO₂ 値を表示せず、食品ロス削減量・関連売上高・利用件数は引き続き表示します。過去の利用記録に係数を補完しません。

## 環境構築・起動方法

新しく作成した**空の開発用データベース**で migration を適用してから起動します。既存データを含むデータベースには、この手順をそのまま適用しないでください。

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver
```

### 既存の統合環境を毎日起動する（Windows）

バックエンドのルートで次のコマンドを実行します。起動スクリプトは、このリポジトリの仮想環境で `food_rescue_integration_dev` に接続し、未適用の migration があれば一覧を表示して停止します。既存 DB の変更には、計画とデータへの影響を確認し、プロジェクト責任者の承認を得てください。

```powershell
Get-Service postgresql*
.\scripts\start_local.ps1
```

別のターミナルをフロントエンドのルートで開き、`npm.cmd run dev` を実行します。ブラウザーで `http://127.0.0.1:3000/#/auth` を開き、「新規登録」から名前、メールアドレス、パスワードを入力します。登録後は自動でログインし、マイページに移動します。終了時は各ターミナルで Ctrl+C を押します。

登録画面でエラーが出た場合は、ブラウザーの Network で `POST /api/v1/auth/register`（成功時 201）、直後の `POST /api/v1/auth/login`（200）、商品一覧の GET を区別してください。価格関連の migration が不足すると、登録と独立して在庫ロットの取得が 500 になります。登録が 201 なら、同じアカウントでログインできます。

利用者の商品一覧は `http://127.0.0.1:3000/#/products`、店舗アカウントのダッシュボードは `http://127.0.0.1:3000/#/store` です。管理サイトの権限は店舗ロールと別に管理します。起動後は `http://127.0.0.1:8000/admin/` で Django Admin にアクセスできます。開発環境では `http://127.0.0.1:8000/api/docs/` から API 仕様を確認できます。

統合用 DB には、架空のレシピセットとレジ確認までを含むデモデータを投入できます。現在の初期データは架空の２チェーン・３店舗、商品40件、承認済みレシピ13件、複数の在庫ロットとクーポン条件を収録します。既存データを残したまま投入でき、`seed_phase2` の再実行は同じ商品・レシピ・利用履歴を重複作成しません。在庫の期限が過ぎた場合は、既存ロットを改変せず新しいデモ用ロットを追加するため、在庫ロットの総数は実行日によって変わります。画面で使用する利用者・管理者・編集者・スタッフのテストアカウントは、Git 管理外の JSON ファイルを `FOOD_RESCUE_INTEGRATION_CREDENTIALS_FILE` に指定し、`provision_integration_accounts` で一度だけ登録します。JSON には `customer`、`manager`、`editor`、`staff` の各パスワードを設定します。パスワードを README や Git に記載しないでください。既存の未承認レシピを自動承認しません。

```powershell
.\.venv\Scripts\python.exe manage.py seed_phase2
$env:FOOD_RESCUE_INTEGRATION_CREDENTIALS_FILE = '<リポジトリ外のJSONファイル>'
.\.venv\Scripts\python.exe manage.py provision_integration_accounts
```

### デモ用架空データ

開発・卒業制作の発表には架空の店舗、商品、在庫、キャンペーン、利用者、レシピ、取引例を使用できます。産地・製造地・営業時間・連絡先は発表用の設定です。店舗の電話番号には発信できない文字を含めます。実店舗や市販商品の表示には転用しないでください。

既存の統合 DB で台帳を補完する場合は、次の順に対象件数を確認し、実行後に再度プレビューしてください。新規の空の統合 DB は通常の `seed_phase2` で初期化します。

```powershell
.\.venv\Scripts\python.exe manage.py seed_phase2 --complete-catalogue --dry-run
.\.venv\Scripts\python.exe manage.py seed_phase2 --complete-catalogue
.\.venv\Scripts\python.exe manage.py seed_phase2 --complete-catalogue --dry-run
```

対象は識別できた架空店舗とカタログ商品です。未入力の産地（加工品は製造地）、説明、規格、店舗情報を補完し、入力済みの値と手入力商品を保持します。JAN を持たない既存の種データには店内用番号を補います。既知の例外として、初期データの食パンの旧 JAN は、デモロットとの対応および番号の重複がないことを確認してチェック桁を訂正します。過去の購入・クーポンの履歴、未審査レシピの公開状態、外部資料の出典・ライセンスはこの補完の対象外です。

在庫の確認と補充は、統合環境のバックエンドルートで実行します。

```powershell
.\.venv\Scripts\python.exe manage.py migrate --plan --check
.\.venv\Scripts\python.exe manage.py seed_phase2 --status
.\.venv\Scripts\python.exe manage.py seed_phase2 --replenish-only --dry-run
.\.venv\Scripts\python.exe manage.py seed_phase2 --replenish-only
```

`--status` は店舗別の商品数と補充予定数を読み取り専用で表示します。起動時にも同じ確認を行います。補充は架空の3店舗のカタログ商品について、東京の日付で期限内かつ残数のあるロットがない場合に、新しい識別番号のロットを追加します。既存ロットの期限・数量と過去のクーポン取引は保持します。初回の商品・レシピ・キャンペーン登録には通常の `seed_phase2` を使用してください。

## テスト実行方法

Codex を使わずに、バックエンドのリポジトリルートから共通のローカル検証コマンドを実行できます。Windows PowerShell では `python`、Linux では `python3` を使用します。Django の実行には `.venv` の Python が自動選択されます。

```powershell
python scripts/verify_local.py --mode backend
python scripts/verify_local.py --mode frontend
python scripts/verify_local.py --mode full --timeout 1800
python scripts/verify_local.py --mode focused --backend-target api.test_phase34b
python scripts/verify_local.py --mode focused --frontend-test-file src/api/acquisition.test.ts
python scripts/verify_local.py --mode browser
```

Linux では同じリポジトリルートから `python3 scripts/verify_local.py --mode full` を実行します。フロントエンドが兄弟ディレクトリ以外にある場合は `--frontend-root /path/to/food-rescue-frontend` を指定します。

`backend` は Django check、migration の差分確認、OpenAPI 検証、全 PostgreSQL テストを実行します。`frontend` は既存の npm テスト、TypeScript、Vite ビルドを実行します。`full` は両方です。`focused` は指定したテストだけを実行します。各実行の詳細ログ、`summary.json`、`summary.md` は Git 管理外の `artifacts/verification/` に保存され、件数・失敗・スキップ・時間・終了コードを確認できます。

ローカルの DB テストは既存の `test_food_rescue_phase2_dev` の名前・所有者・loopback 接続を確認した後に `--keepdb` で実行します。対象 DB が存在しない場合はテストを開始せず失敗として記録します。`food_rescue_phase2_dev` と `food_rescue_integration_dev` のアプリケーションデータは変更しません。自動テスト中は Gemini/Tavily の呼び出しを無効化します。GitHub Actions は専用の使い捨て PostgreSQL サービスと `scripts/run_ci.sh` を使用します。

`browser` は自動 E2E テスト用のモードです。現在はテストスクリプトと隔離済み Django サーバーの起動手順が未整備のため、安全に `NOT_RUN` と終了コード 3 を返します。これはブラウザーでの受入確認が成功したという意味ではありません。独立 QA と画面・業務フローの受入基準は引き続き必要です。

## 設計書・関連リポジトリ

- [業務要件](docs/BUSINESS_REQUIREMENTS.md)：確定した O-01・O-02・O-09 と、継続検討中の項目を区別
- [データベース資料](docs/database/README.md)と[テーブル設計書](docs/テーブル設計書/26_テーブル設計書.xlsx)
- [API 契約](docs/API_CONTRACT.md)：既存操作、食材セット・クーポン一括取得操作と AI 関連操作の権限、入出力、画面対応を記載
- [Phase 3.4B 実装記録](docs/architecture/PHASE34B_BACKEND_IMPLEMENTATION.md)：承認済みの時間帯割引・在庫更新規則、段階的な API 移行と migration 運用を記載
- [Phase 3.2 統合検証記録](docs/PHASE32_INTEGRATION.md)：17画面の接続範囲、試験結果、確認上の制約を記載
- [Phase 3.3D 結合修正記録](docs/PHASE33D_INTEGRATION.md)：17画面の最新接続判定、期限切れデモ在庫の補充、レジ利用確定と残る境界を記載
- [シーケンス図](docs/シーケンス図/24_シーケンス図.xlsx)、[クラス図](docs/クラス図/25_クラス図.xlsx)、[ユースケース記述・テスト仕様書](docs/ユースケース記述テスト仕様書/07_ユースケース記述テスト仕様書.xlsx)
- [Food Rescue フロントエンド](https://github.com/anhphu24/food-rescue-frontend)

VS Code では **File → Open Workspace from File** から `../Food-Rescue.code-workspace` を開きます。両アプリを独立した Git リポジトリとして扱えます。ローカルの「タスクの実行」から `Food Rescue: start local` を選ぶと、既存の `Backend: start Django` と `Frontend: start Vite` をまとめて起動できます。
