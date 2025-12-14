# MCP + Ollama チャットボット アプリケーション仕様書

## 1. アプリケーション概要

### 1.1 目的
Model Context Protocol (MCP) を使用した足し算ツールサーバと、Ollamaと連携するWebベースのチャットボットを提供する。リアルタイム通信ログ機能により、開発・デバッグを支援する。

### 1.2 主要機能
- MCPプロトコルによる足し算ツール提供（HTTP版）
- HTTP/Server-Sent Events による高速通信
- 複数Ollamaモデル対応（llama3.2:3b, qwen2.5:7b, mistral:7b）
- Webベースのリアルタイムチャットインターフェース
- 自動足し算検出と実行
- **リアルタイムデバッグ機能**（WebSocket通信ログ）
- 自動リトライ機能（タイムアウト・エラー処理）
- 包括的システム状態監視

### 1.3 技術スタック
- **MCPサーバ**: Python + FastAPI + uvicorn
- **Webクライアント**: Python + Flask + Flask-SocketIO
- **フロントエンド**: HTML/CSS/JavaScript + Socket.IO
- **AI モデル**: Ollama (複数モデル対応)
- **通信プロトコル**: HTTP/JSON + WebSocket + Server-Sent Events

## 2. システム構成

### 2.1 アーキテクチャ図
```
┌─────────────┐ HTTP/WS ┌──────────────────┐ HTTP ┌─────────────────┐ HTTP ┌─────────────┐
│ Webブラウザ │◄──────►│ Flask Webアプリ  │◄────►│ FastAPI MCPサーバ│◄────►│ Ollama AI   │
│ (UI/Debug)  │         │ + SocketIO :5000 │      │ + SSE    :8000  │      │ Multi-Model │
└─────────────┘         └──────────────────┘      └─────────────────┘      │ :11434      │
       ▲                           │                        │               └─────────────┘
       │ WebSocket                 │ subprocess             │
       │ (Debug Logs)              ▼                        ▼
       │                 ┌─────────────────┐      ┌─────────────────┐
       └─────────────────│ Debug Log       │      │ Tool Execution  │
                         │ System          │      │ (add_numbers)   │
                         └─────────────────┘      └─────────────────┘
```

### 2.2 ポート・プロトコル構成
- **5000**: Flask Webアプリケーション
  - HTTP: チャットUI、REST API
  - WebSocket: リアルタイムデバッグログ配信
- **8000**: FastAPI MCPサーバ
  - HTTP: ツール実行、状態確認
  - SSE: MCPプロトコル通信（将来拡張用）
- **11434**: Ollama API サーバ
  - HTTP: AI会話、モデル管理

### 2.3 プロセス・通信構成
1. **メインプロセス**: Flask + SocketIO Webアプリケーション
   - チャットUI提供
   - WebSocketでデバッグログ配信
   - MCPサーバプロセス管理
2. **サブプロセス**: FastAPI MCPサーバ (自動起動/停止)
   - ツール実行エンジン
   - HTTP APIエンドポイント
3. **外部サービス**: Ollama (手動起動が必要)
   - 複数AIモデル管理
   - 自動リトライ・タイムアウト処理

## 3. MCPサーバ仕様

### 3.1 ファイル: `mcp_add_server.py`

### 3.2 提供ツール

#### 3.2.1 add_numbers ツール
- **名前**: `add_numbers`
- **説明**: 2つの数値を足し算する
- **入力パラメータ**:
  ```json
  {
    "type": "object",
    "properties": {
      "a": {"type": "number", "description": "最初の数値"},
      "b": {"type": "number", "description": "2番目の数値"}
    },
    "required": ["a", "b"]
  }
  ```
- **出力**: `"{a} + {b} = {result}"` 形式のテキスト

### 3.3 HTTPエンドポイント

#### 3.3.1 Server-Sent Events エンドポイント
- **URL**: `GET /sse`
- **用途**: MCPプロトコル通信 (将来拡張用)
- **レスポンス**: `text/event-stream`

#### 3.3.2 ツール一覧取得
- **URL**: `GET /tools`
- **用途**: 利用可能なツール一覧の取得
- **レスポンス**:
  ```json
  {
    "tools": [
      {
        "name": "add_numbers",
        "description": "2つの数値を足し算する",
        "inputSchema": {...}
      }
    ]
  }
  ```

#### 3.3.3 ツール直接実行
- **URL**: `POST /call-tool`
- **用途**: ツールの直接実行
- **リクエスト**:
  ```json
  {
    "name": "add_numbers",
    "arguments": {"a": 3, "b": 5}
  }
  ```
- **レスポンス**:
  ```json
  {
    "success": true,
    "result": [{"type": "text", "text": "3 + 5 = 8"}]
  }
  ```

## 4. Webクライアント仕様

### 4.1 ファイル: `web_chat_client.py`

### 4.2 クラス: MCPChatBot

#### 4.2.1 主要メソッド
- `start_mcp_server()`: MCPサーバプロセス起動
- `stop_mcp_server()`: MCPサーバプロセス停止
- `use_add_tool(a, b)`: 足し算ツール実行
- `chat_with_ollama(message, tools_result)`: Ollama会話処理
- `process_message(message)`: メッセージ処理 (足し算検出 + Ollama会話)

### 4.3 Flask エンドポイント

#### 4.3.1 チャットページ
- **URL**: `GET /`
- **用途**: チャットUIの表示
- **レスポンス**: `templates/chat.html`

#### 4.3.2 メッセージ処理
- **URL**: `POST /chat`
- **用途**: ユーザーメッセージの処理
- **リクエスト**:
  ```json
  {"message": "3 + 5を計算して"}
  ```
- **レスポンス**:
  ```json
  {
    "success": true,
    "calculation": "3 + 5 = 8",
    "response": "計算結果は8です。他にも何か計算しましょうか？"
  }
  ```

#### 4.3.3 MCP接続初期化
- **URL**: `GET /init`
- **用途**: MCPサーバの起動
- **レスポンス**:
  ```json
  {"success": true}
  ```

#### 4.3.4 MCP状態確認
- **URL**: `GET /status`
- **用途**: MCPサーバの稼働状況確認
- **レスポンス**:
  ```json
  {
    "connected": true,
    "server_url": "http://localhost:8000",
    "tools_count": 1,
    "tools": [...]
  }
  ```

## 5. フロントエンド仕様

### 5.1 ファイル: `templates/chat.html`

### 5.2 主要機能

#### 5.2.1 チャットインターフェース
- リアルタイムメッセージ表示
- ユーザー/ボットメッセージの区別表示
- 計算結果のハイライト表示
- スクロール自動追従

#### 5.2.2 サーバ管理
- MCPサーバ起動ボタン
- サーバ状態表示
- 接続状態の視覚的フィードバック

#### 5.2.3 JavaScript機能
- `initConnection()`: MCPサーバ起動
- `checkStatus()`: サーバ状態確認
- `sendMessage()`: メッセージ送信
- `addMessage()`: メッセージ表示追加

## 6. データフロー

### 6.1 メッセージ処理フロー
```
1. ユーザー入力 (Web UI)
2. JavaScript → Flask (/chat)
3. Flask → 足し算パターン検出
4. Flask → FastAPI MCP サーバ (/call-tool) [足し算がある場合]
5. Flask → Ollama API (/api/generate)
6. Flask → JavaScript (結果返却)
7. JavaScript → UI更新
```

### 6.2 足し算検出ロジック
- **正規表現**: `(\d+(?:\.\d+)?)\s*\+\s*(\d+(?:\.\d+)?)`
- **対応形式**: 
  - `3 + 5`
  - `10.5 + 2.3`
  - `3+5` (スペースなし)

## 7. リアルタイムデバッグ機能

### 7.1 デバッグシステム概要
- **WebSocket通信**: Flask-SocketIOによるリアルタイムログ配信
- **カテゴリ別ログ**: SYSTEM, MCP, OLLAMA の3分類
- **詳細情報**: URL、リクエスト/レスポンス、タイミング情報
- **自動管理**: 最新100件保持、自動スクロール

### 7.2 ログカテゴリ

#### 7.2.1 SYSTEMログ
- WebSocket接続・切断
- デバッグモード切り替え
- プロセス管理（MCPサーバ起動・停止）

#### 7.2.2 MCPログ  
- ツール実行リクエスト（POST /call-tool）
- ヘルスチェック（GET /tools）
- レスポンス情報（ステータス、サイズ、時間）

#### 7.2.3 OLLAMAログ
- AI応答リクエスト（POST /api/generate）
- モデル一覧取得（GET /api/tags）
- リトライ・タイムアウト情報

### 7.3 デバッグUI機能
- **表示切り替え**: 🔧デバッグボタンでUI表示・非表示
- **ログ制御**: デバッグ開始/停止、ログクリア
- **視覚的分類**: カテゴリ別色分け表示
- **詳細データ**: JSON形式での詳細情報表示

## 8. エラーハンドリング・リトライ機能

### 8.1 MCPサーバエラー処理
- **起動失敗**: 15秒間の段階的ヘルスチェック
- **ツール実行失敗**: HTTP通信エラー、ツール内部エラー詳細表示
- **接続断絶**: プロセス状態監視、自動再起動

### 8.2 Ollama連携エラー・リトライ
- **タイムアウト処理**: 60秒タイムアウト、最大2回リトライ
- **接続エラー**: ConnectionError検出、即座に停止
- **モデルエラー**: 404エラー検出、利用可能モデル提案
- **レスポンスエラー**: HTTPステータス別処理

#### 8.2.1 リトライロジック
```python
for attempt in range(max_retries + 1):  # 最大3回試行
    try:
        response = requests.post(url, json=payload, timeout=60)
        if response.status_code == 200:
            return success_response
        elif response.status_code == 404:
            return model_not_found_error  # リトライなし
        else:
            if attempt < max_retries:
                continue  # リトライ
    except Timeout:
        if attempt < max_retries:
            continue  # タイムアウト時リトライ
```

### 8.3 Web UI エラー処理
- **通信エラー**: JavaScript fetch失敗時の詳細表示
- **状態エラー**: MCP未接続時の操作制限
- **視覚的フィードバック**: 計算成功時のステータス表示

## 8. セキュリティ考慮事項

### 8.1 CORS設定
- FastAPI: `allow_origins=["*"]` (開発用設定)
- 本番環境では適切なオリジン制限が必要

### 8.2 入力検証
- 数値パラメータの型チェック
- SQLインジェクション対策不要 (DBアクセスなし)

### 8.3 プロセス管理
- サブプロセスの適切な終了処理
- リソースリーク防止

## 9. テスト仕様・実行方法

### 9.1 テストファイル一覧
- **`test_mcp_http.py`**: MCPサーバ機能テスト
- **`debug_mcp_startup.py`**: MCPサーバ起動デバッグ
- **手動テスト**: Webブラウザでの統合テスト

### 9.2 自動テスト実行

#### 9.2.1 MCPサーバテスト
```bash
# 基本的なMCPサーバ機能テスト
python test_mcp_http.py

# 期待される出力:
# === MCP HTTP サーバ テスト ===
# 1. MCPサーバを起動中...
# 2. ツール一覧を取得...
#    ✓ ツール一覧取得成功
# 3. 足し算ツールをテスト...
#    ✓ 結果: 🧮 足し算の計算結果...
# === テスト完了 ===
```

#### 9.2.2 MCPサーバ起動デバッグ
```bash
# MCPサーバの詳細起動ログ確認
python debug_mcp_startup.py

# 期待される出力:
# === MCP サーバ起動デバッグ ===
# 1. MCPサーバプロセスを起動中...
#    プロセスID: 12345
#    ヘルスチェック試行 1...
#    ✓ MCPサーバが正常に起動しました (1秒後)
```

### 9.3 手動テスト手順

#### 9.3.1 基本機能テスト
1. **環境準備**
   ```bash
   # 仮想環境アクティベート
   source venv/bin/activate
   
   # Ollama起動確認
   curl http://localhost:11434/api/tags
   ```

2. **アプリケーション起動**
   ```bash
   python web_chat_client.py
   ```

3. **機能確認チェックリスト**
   - [ ] http://localhost:5000 でチャット画面表示
   - [ ] "MCPサーバを起動" ボタンでサーバ起動
   - [ ] "3 + 5を計算して" で計算実行
   - [ ] "システム状態" でMCP・Ollama状態確認
   - [ ] "🔧デバッグ" でリアルタイムログ表示

#### 9.3.2 デバッグ機能テスト
1. **デバッグモード有効化**
   - 🔧デバッグボタン → デバッグ領域表示
   - "デバッグ開始" → ログ監視開始

2. **ログ確認項目**
   - [ ] SYSTEM: WebSocket接続ログ
   - [ ] MCP: ツール実行リクエスト・レスポンス
   - [ ] OLLAMA: AI応答リクエスト・レスポンス
   - [ ] エラー時のリトライログ

### 9.4 テストケース詳細

#### 9.4.1 計算機能テスト
```python
test_cases = [
    {"a": 3, "b": 5, "expected": 8},        # 整数
    {"a": 10.5, "b": 2.3, "expected": 12.8}, # 小数
    {"a": -1, "b": 1, "expected": 0},        # 負数
    {"a": 0, "b": 0, "expected": 0},         # ゼロ
    {"a": 999, "b": 1, "expected": 1000}     # 大きな数
]
```

#### 9.4.2 エラーケーステスト
```python
error_cases = [
    "MCPサーバ未起動時のツール実行",
    "Ollama未起動時のAI応答",
    "無効なモデル名指定",
    "ネットワークタイムアウト",
    "不正なJSON形式リクエスト"
]
```

### 9.5 パフォーマンステスト

#### 9.5.1 レスポンス時間測定
```bash
# 計算処理時間測定
time curl -X POST http://localhost:8000/call-tool \
  -H "Content-Type: application/json" \
  -d '{"name":"add_numbers","arguments":{"a":3,"b":5}}'

# 期待値: < 100ms
```

#### 9.5.2 同時接続テスト
```bash
# 複数WebSocketクライアント接続テスト
# (デバッグログ機能の負荷確認)
for i in {1..10}; do
  node -e "
    const io = require('socket.io-client');
    const socket = io('http://localhost:5000');
    socket.on('connect', () => console.log('Connected:', i));
  " &
done
```

## 10. 依存関係

### 10.1 Python パッケージ (`requirements.txt`)
```
mcp              # Model Context Protocol SDK
flask            # Web フレームワーク
requests         # HTTP クライアント
fastapi          # API フレームワーク
uvicorn          # ASGI サーバ
sseclient-py     # Server-Sent Events クライアント
```

### 10.2 外部サービス
- **Ollama**: AI会話エンジン
  - インストール: https://ollama.com
  - モデル: llama3.2

## 11. デプロイメント

### 11.1 ローカル開発環境
1. 仮想環境作成・有効化: `python -m venv venv && source venv/bin/activate`
2. 依存関係インストール: `pip install -r requirements.txt`
3. Ollama起動: `ollama serve`
4. アプリ起動: `python web_chat_client.py`
5. ブラウザアクセス: http://localhost:5000

### 11.2 本番環境考慮事項
- WSGI/ASGI サーバ設定 (Gunicorn, Uvicorn)
- 環境変数による設定管理
- ログ設定とモニタリング
- セキュリティ設定 (CORS, HTTPS)

## 12. 拡張性

### 12.1 ツール追加
- `@mcp_server.list_tools()` にツール定義追加
- `@mcp_server.call_tool()` に実行ロジック追加

### 12.2 AI モデル変更
- `ollama_url` 設定変更
- モデル名パラメータ変更

### 12.3 UI拡張
- WebSocket対応によるリアルタイム通信
- ファイルアップロード機能
- チャット履歴保存

## 13. 既知の制限事項

### 13.1 機能制限
- 足し算のみサポート (他の演算子は未対応)
- 1つのメッセージに1つの計算のみ検出
- チャット履歴の永続化なし

### 13.2 性能制限
- 同期処理によるレスポンス待機
- Ollamaモデルの応答速度に依存
- メモリ内でのみデータ保持

### 13.3 互換性制限
- Python 3.8+ 必須
- Ollama APIとの依存関係
- MCP SDK バージョン依存