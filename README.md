# MCP + Ollama チャットボット (HTTP版)

Streamable HTTP (Server-Sent Events) を使用してMCPサーバと通信し、Ollamaと連携するWebベースのチャットボットです。

## 機能

- **MCPサーバ (HTTP版)**: 足し算ツール (`add_numbers`)
  - FastAPI + Server-Sent Events
  - HTTP/RESTエンドポイント
  - ポート8000でサービス提供

- **Webチャット**: FlaskベースのWebインターフェース
  - リアルタイムチャット
  - MCPサーバ状態監視
  - ポート5000でサービス提供

- **Ollama連携**: 複数のAIモデルとの会話（llama3.2:3b, qwen2.5:7b, mistral:7b）
  - タイムアウト: 60秒
  - 自動リトライ: 最大2回
  - エラーハンドリング: タイムアウト・接続エラーに対応
- **自動計算検出**: メッセージ内の足し算式を自動検出して計算
- **自動モデル選択**: 利用可能なモデルから最適なものを自動選択
- **デバッグ機能**: リアルタイム通信ログ（MCP・Ollama・システムの通信内容を監視）

## アーキテクチャ

```
[Webブラウザ] ←→ [Flask Webアプリ:5000] ←→ [FastAPI MCPサーバ:8000] ←→ [Ollama:11434]
```

## セットアップ

1. 仮想環境を作成・有効化:
```bash
python -m venv venv
source venv/bin/activate  # Linux/Mac
# または
venv\Scripts\activate     # Windows
```

2. 依存関係をインストール:
```bash
pip install -r requirements.txt
```

3. Ollamaをインストールして起動:
```bash
# Ollamaのインストール (https://ollama.com)
curl -fsSL https://ollama.com/install.sh | sh

# 推奨モデルをダウンロード（以下のいずれか）
ollama pull llama3.2:3b     # 軽量版（推奨）
ollama pull qwen2.5:7b      # 代替モデル
ollama pull mistral:7b      # 代替モデル

# Ollamaサーバーを起動
ollama serve
```

## 起動方法

### 方法1: 自動起動（推奨）
1. Webチャットクライアントを起動:
```bash
python web_chat_client.py
```

2. ブラウザでアクセス:
   - ローカル: http://localhost:5000
   - 外部ネットワーク: http://[あなたのIPアドレス]:5000

3. "MCPサーバを起動" ボタンをクリック

### 方法2: 手動起動
1. MCPサーバを起動:
```bash
python mcp_add_server.py
```

2. 別ターミナルでWebクライアントを起動:
```bash
python web_chat_client.py
```

## テスト

MCPサーバの動作をテスト:
```bash
python test_mcp_http.py
```

## HTTP エンドポイント

### MCPサーバ (http://localhost:8000)
- `GET /tools` - 利用可能なツール一覧
- `POST /call-tool` - ツール直接実行
- `GET /sse` - Server-Sent Events通信

### Webクライアント (http://localhost:5000)
- `GET /` - チャットページ
- `POST /chat` - メッセージ処理
- `GET /init` - MCPサーバ起動
- `GET /status` - MCPサーバ状態確認
- `GET /ollama-status` - Ollama状態確認
- `GET /system-status` - システム全体状態確認
- `POST /debug-mode` - デバッグモード切り替え
- `WebSocket` - リアルタイムデバッグログ配信

## 使用例

- "3 + 5を計算して" → 自動で足し算を実行
- "10.5 + 2.3は?" → 小数の足し算も対応
- 一般的な会話もOllamaが応答

## デバッグ機能

1. **デバッグモード有効化**: Webチャット画面の「🔧 デバッグ」ボタンをクリック
2. **ログ監視開始**: 「デバッグ開始」ボタンでリアルタイムログ監視を開始
3. **通信ログ確認**: MCP・Ollama・システムの通信内容をリアルタイムで表示
4. **ログ分類**:
   - 🟢 **SYSTEM**: WebSocket接続、デバッグ状態変更
   - 🔵 **MCP**: MCPサーバとの通信（ツール実行、レスポンス）
   - 🟡 **OLLAMA**: Ollamaとの通信（AI応答、モデル情報）

### ログ表示例
```
[14:25:30.123] MCP: POST http://localhost:8000/call-tool - 足し算ツール実行開始: 3 + 5
  {"method": "POST", "url": "http://localhost:8000/call-tool", "request": {...}}
[14:25:30.456] MCP: RESPONSE http://localhost:8000/call-tool - HTTP 200
  {"status_code": 200, "response_size": 234, "response_time": "0.333s"}
[14:25:31.789] OLLAMA: POST http://localhost:11434/api/generate - Ollama API リクエスト開始
  {"method": "POST", "url": "http://localhost:11434/api/generate", "model": "llama3.2:3b", ...}
[14:25:32.456] SYSTEM: WebSocket /socket.io/ - クライアント接続: abc123
  {"event": "connect", "client_id": "abc123", "endpoint": "/socket.io/"}
```

## ファイル構成

- `mcp_add_server.py`: MCPサーバ（HTTP版、FastAPI）
- `web_chat_client.py`: WebクライアントとOllama連携（Flask）
- `templates/chat.html`: Webインターフェース
- `test_mcp_http.py`: MCPサーバテストスクリプト
- `requirements.txt`: Python依存関係

## 通信プロトコル

- **MCP通信**: HTTP/JSON + Server-Sent Events
- **Ollama通信**: HTTP/JSON
- **Web通信**: HTTP/WebSocket (将来対応予定)