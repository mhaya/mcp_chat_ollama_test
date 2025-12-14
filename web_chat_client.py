#!/usr/bin/env python3
"""
MCP Webチャットクライアント (HTTP版)

Streamable HTTP (Server-Sent Events) を使用してMCPサーバと通信し、
Ollamaと連携するWebベースのチャットボットです。

主な機能:
- HTTP経由でMCPサーバと通信
- Server-Sent Events でのストリーミング通信
- Ollama (llama3.2) との連携
- 自動足し算検出と実行
- リアルタイムWebチャットインターフェース
"""

import json
import re
import subprocess
import time
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, emit
import requests


# アプリケーション設定
class Config:
    """アプリケーション設定クラス"""
    SECRET_KEY = 'debug_secret_key_for_mcp_chat'
    MCP_SERVER_URL = "http://localhost:8000"
    OLLAMA_URL = "http://localhost:11434/api/generate"
    OLLAMA_TAGS_URL = "http://localhost:11434/api/tags"
    MCP_SERVER_STARTUP_TIMEOUT = 15
    OLLAMA_REQUEST_TIMEOUT = 60
    OLLAMA_MAX_RETRIES = 2
    PREFERRED_MODELS = ["llama3.2:3b", "qwen2.5:7b", "mistral:7b", "llama3.2"]
    HOST = '0.0.0.0'
    PORT = 5000
    DEBUG = True


app = Flask(__name__)
app.config['SECRET_KEY'] = Config.SECRET_KEY
socketio = SocketIO(app, cors_allowed_origins="*")


class MCPChatBot:
    """MCP チャットボットクライアント"""
    
    def __init__(self):
        self.config = Config()
        self.mcp_server_url = self.config.MCP_SERVER_URL
        self.ollama_url = self.config.OLLAMA_URL
        self.ollama_tags_url = self.config.OLLAMA_TAGS_URL
        self.mcp_server_process: Optional[subprocess.Popen] = None
        self.mcp_connected = False
        self.available_models: List[str] = []
        self.selected_model: Optional[str] = None
        self.debug_mode = False
    
    def log_debug(self, category: str, message: str, data: Optional[Dict] = None) -> None:
        """
        デバッグログを出力しWebSocketで配信
        
        Args:
            category: ログカテゴリ (MCP, OLLAMA, SYSTEM)
            message: ログメッセージ
            data: 追加データ（オプション）
        """
        if not self.debug_mode:
            return
            
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        log_entry = {
            "timestamp": timestamp,
            "category": category,
            "message": message,
            "data": data
        }
        
        # WebSocketでリアルタイム配信
        socketio.emit('debug_log', log_entry)
        
        # コンソールにも出力
        print(f"[{timestamp}] {category}: {message}")
        
    def start_mcp_server(self) -> bool:
        """MCPサーバプロセスを開始
        
        Returns:
            bool: 起動成功時True
        """
        try:
            print("MCPサーバを起動中...")
            self.mcp_server_process = subprocess.Popen(
                ["python", "/home/mhaya/mcp/mcp_add_server.py"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1
            )
            
            return self._wait_for_server_startup()
                
        except Exception as e:
            print(f"MCPサーバ起動エラー: {e}")
            return False
    
    def _wait_for_server_startup(self) -> bool:
        """MCPサーバの起動を待機
        
        Returns:
            bool: 起動成功時True
        """
        max_retries = self.config.MCP_SERVER_STARTUP_TIMEOUT
        
        for i in range(max_retries):
            time.sleep(1)
            
            # プロセス異常終了チェック
            if self._check_process_health():
                return False
            
            # ヘルスチェック実行
            if self._perform_health_check(i + 1, max_retries):
                return True
        
        print("MCPサーバのヘルスチェック失敗: タイムアウト")
        return False
    
    def _check_process_health(self) -> bool:
        """プロセスの異常終了をチェック
        
        Returns:
            bool: 異常終了時True
        """
        if self.mcp_server_process and self.mcp_server_process.poll() is not None:
            stdout, stderr = self.mcp_server_process.communicate()
            print(f"MCPサーバプロセスが予期せず終了しました")
            print(f"STDOUT: {stdout}")
            print(f"STDERR: {stderr}")
            return True
        return False
    
    def _perform_health_check(self, current_retry: int, max_retries: int) -> bool:
        """ヘルスチェックを実行
        
        Args:
            current_retry: 現在の試行回数
            max_retries: 最大試行回数
            
        Returns:
            bool: ヘルスチェック成功時True
        """
        try:
            health_url = f"{self.mcp_server_url}/tools"
            self.log_debug("MCP", f"GET {health_url} - ヘルスチェック {current_retry}/{max_retries}", {
                "method": "GET",
                "url": health_url,
                "retry": f"{current_retry}/{max_retries}"
            })
            
            response = requests.get(health_url, timeout=2)
            if response.status_code == 200:
                self.mcp_connected = True
                self.log_debug("MCP", f"RESPONSE {health_url} - ヘルスチェック成功", {
                    "method": "GET",
                    "url": health_url,
                    "status_code": response.status_code,
                    "startup_time": f"{current_retry}秒"
                })
                print(f"MCP HTTPサーバが起動しました ({current_retry}秒後)")
                return True
                
        except requests.exceptions.RequestException:
            # 接続エラーは正常（まだ起動中）
            print(f"起動待機中... ({current_retry}/{max_retries})")
        
        return False
    
    def stop_mcp_server(self) -> None:
        """MCPサーバプロセスを停止"""
        if self.mcp_server_process:
            self.mcp_server_process.terminate()
            self.mcp_server_process.wait()
            self.mcp_connected = False
            print("MCPサーバを停止しました")
    
    def check_ollama_status(self) -> Dict:
        """
        Ollamaサーバの状態と利用可能なモデルを確認
        
        Returns:
            Dict: {"connected": bool, "models": list, "error": str}
        """
        try:
            self.log_debug("OLLAMA", f"GET {self.ollama_tags_url} - モデル一覧取得開始", {
                "method": "GET",
                "url": self.ollama_tags_url
            })
            
            response = requests.get(self.ollama_tags_url, timeout=10)
            
            self.log_debug("OLLAMA", f"RESPONSE {self.ollama_tags_url} - HTTP {response.status_code}", {
                "method": "GET",
                "url": self.ollama_tags_url,
                "status_code": response.status_code,
                "response_time": f"{response.elapsed.total_seconds():.3f}s"
            })
            
            if response.status_code == 200:
                return self._process_ollama_models(response.json())
            else:
                return {"connected": False, "error": f"HTTP {response.status_code}"}
                
        except requests.exceptions.Timeout as e:
            self.log_debug("OLLAMA", f"モデル一覧取得タイムアウト: {str(e)}")
            return {
                "connected": False,
                "error": "タイムアウト (10秒): Ollamaサーバが応答しません"
            }
        except requests.exceptions.ConnectionError as e:
            self.log_debug("OLLAMA", f"モデル一覧取得接続エラー: {str(e)}")
            return {
                "connected": False,
                "error": "接続失敗: Ollamaサーバが起動していません"
            }
        except requests.exceptions.RequestException as e:
            self.log_debug("OLLAMA", f"モデル一覧取得エラー: {str(e)}")
            return {
                "connected": False,
                "error": f"接続エラー: {e}"
            }
    
    def _process_ollama_models(self, data: Dict) -> Dict:
        """Ollamaモデルデータを処理
        
        Args:
            data: Ollama API からのレスポンスデータ
            
        Returns:
            Dict: 処理済みのモデル情報
        """
        models = data.get("models", [])
        self.available_models = [model["name"] for model in models]
        
        # 優先モデルを選択
        for model in self.config.PREFERRED_MODELS:
            if model in self.available_models:
                self.selected_model = model
                break
        else:
            # フォールバック：最初の利用可能なモデル
            self.selected_model = self.available_models[0] if self.available_models else None
        
        return {
            "connected": True,
            "models": self.available_models,
            "selected_model": self.selected_model,
            "total_models": len(self.available_models)
        }
    
    def use_add_tool(self, a: float, b: float) -> str:
        """
        足し算ツールを使用 (HTTP版)
        
        MCPサーバの /call-tool エンドポイントに直接HTTPリクエストを送信して
        足し算ツールを実行します。
        
        Args:
            a: 最初の数値
            b: 2番目の数値
            
        Returns:
            str: 計算結果のテキスト
        """
        if not self.mcp_connected:
            return "MCPサーバに接続されていません"
            
        try:
            return self._execute_add_tool_request(a, b)
                
        except requests.exceptions.RequestException as e:
            self.log_debug("MCP", f"通信エラー: {str(e)}")
            return f"通信エラー: {e}"
        except Exception as e:
            self.log_debug("MCP", f"予期しないエラー: {str(e)}")
            return f"ツール実行エラー: {e}"
    
    def _execute_add_tool_request(self, a: float, b: float) -> str:
        """足し算ツールのHTTPリクエストを実行
        
        Args:
            a: 最初の数値
            b: 2番目の数値
            
        Returns:
            str: 計算結果
        """
        request_data = {
            "name": "add_numbers",
            "arguments": {"a": a, "b": b}
        }
        
        endpoint_url = f"{self.mcp_server_url}/call-tool"
        self.log_debug("MCP", f"POST {endpoint_url} - 足し算ツール実行開始: {a} + {b}", {
            "method": "POST",
            "url": endpoint_url,
            "request": request_data
        })
        
        response = requests.post(endpoint_url, json=request_data, timeout=10)
        
        self.log_debug("MCP", f"RESPONSE {endpoint_url} - HTTP {response.status_code}", {
            "method": "POST",
            "url": endpoint_url,
            "status_code": response.status_code,
            "response_size": len(response.content) if response.content else 0,
            "response_time": f"{response.elapsed.total_seconds():.3f}s"
        })
        
        return self._process_add_tool_response(response)
    
    def _process_add_tool_response(self, response: requests.Response) -> str:
        """足し算ツールのレスポンスを処理
        
        Args:
            response: HTTPレスポンス
            
        Returns:
            str: 処理結果メッセージ
        """
        if response.status_code == 200:
            data = response.json()
            if data.get("success"):
                results = data.get("result", [])
                if results:
                    result_text = results[0].get("text", "計算結果がありません")
                    self.log_debug("MCP", "足し算ツール実行成功", {
                        "result": result_text[:100] + "..." if len(result_text) > 100 else result_text
                    })
                    return result_text
                else:
                    self.log_debug("MCP", "計算結果が空でした")
                    return "計算結果がありません"
            else:
                error_msg = data.get('error', '不明なエラー')
                self.log_debug("MCP", f"ツール実行失敗: {error_msg}")
                return f"ツール実行エラー: {error_msg}"
        else:
            self.log_debug("MCP", f"HTTPエラー: {response.status_code}")
            return f"HTTP エラー: {response.status_code}"
    
    def chat_with_ollama(self, message: str, tools_result: Optional[str] = None, 
                        max_retries: Optional[int] = None, timeout: Optional[int] = None) -> str:
        """
        Ollamaとチャット
        
        メッセージを送信してAIからの応答を取得します。
        利用可能なモデルから自動選択を行います。
        
        Args:
            message: チャットメッセージ
            tools_result: ツール実行結果（オプション）
            max_retries: 最大リトライ回数
            timeout: タイムアウト時間（秒）
            
        Returns:
            str: Ollamaからの応答
        """
        max_retries = max_retries or self.config.OLLAMA_MAX_RETRIES
        timeout = timeout or self.config.OLLAMA_REQUEST_TIMEOUT
        
        for attempt in range(max_retries + 1):
            try:
                result = self._attempt_ollama_request(message, tools_result, attempt, max_retries, timeout)
                if result:
                    return result
                    
            except requests.exceptions.Timeout as e:
                if self._handle_timeout_error(e, attempt, max_retries, timeout):
                    continue
                return f"Ollama接続エラー: タイムアウト ({timeout}秒) - サーバが応答しません"
                
            except requests.exceptions.ConnectionError as e:
                self.log_debug("OLLAMA", f"接続失敗: {str(e)}")
                return "Ollama接続エラー: Ollamaサーバが起動していません"
                
            except requests.exceptions.RequestException as e:
                if self._handle_request_error(e, attempt, max_retries):
                    continue
                return f"Ollama接続エラー: リクエストエラー: {str(e)}"
                
            except Exception as e:
                error_msg = f"予期しないエラー: {str(e)}"
                self.log_debug("OLLAMA", error_msg, {
                    "attempt": attempt + 1,
                    "error_type": type(e).__name__
                })
                return f"Ollama接続エラー: {error_msg}"
        
        return "Ollamaエラー: 全ての試行が失敗しました"
    
    def _attempt_ollama_request(self, message: str, tools_result: Optional[str], 
                              attempt: int, max_retries: int, timeout: int) -> Optional[str]:
        """Ollamaリクエストの一回の試行
        
        Args:
            message: メッセージ
            tools_result: ツール結果
            attempt: 現在の試行回数
            max_retries: 最大リトライ回数
            timeout: タイムアウト時間
            
        Returns:
            Optional[str]: 成功時の応答、失敗時はNone
        """
        prompt = self._build_prompt(message, tools_result)
        model_to_use = self.selected_model or self.config.PREFERRED_MODELS[0]
        
        payload = {
            "model": model_to_use,
            "prompt": prompt,
            "stream": False
        }
        
        self._log_ollama_request(attempt, max_retries, timeout, model_to_use, prompt)
        
        response = requests.post(self.ollama_url, json=payload, timeout=timeout)
        
        self._log_ollama_response(response, attempt)
        
        return self._process_ollama_response(response, model_to_use, attempt, max_retries)
    
    def _build_prompt(self, message: str, tools_result: Optional[str]) -> str:
        """プロンプトを構築
        
        Args:
            message: メッセージ
            tools_result: ツール結果
            
        Returns:
            str: 構築されたプロンプト
        """
        prompt = message
        if tools_result:
            prompt += f"\n\n計算結果: {tools_result}"
        return prompt
    
    def _log_ollama_request(self, attempt: int, max_retries: int, timeout: int, 
                           model: str, prompt: str) -> None:
        """Ollamaリクエストのログ出力"""
        attempt_info = f"試行 {attempt + 1}/{max_retries + 1}" if attempt > 0 else ""
        self.log_debug("OLLAMA", f"POST {self.ollama_url} - Ollama API リクエスト開始 {attempt_info}", {
            "method": "POST",
            "url": self.ollama_url,
            "model": model,
            "prompt_length": len(prompt),
            "prompt_preview": prompt[:100] + "..." if len(prompt) > 100 else prompt,
            "timeout": timeout,
            "attempt": attempt + 1,
            "max_attempts": max_retries + 1
        })
    
    def _log_ollama_response(self, response: requests.Response, attempt: int) -> None:
        """Ollamaレスポンスのログ出力"""
        self.log_debug("OLLAMA", f"RESPONSE {self.ollama_url} - HTTP {response.status_code}", {
            "method": "POST",
            "url": self.ollama_url,
            "status_code": response.status_code,
            "response_size": len(response.content) if response.content else 0,
            "response_time": f"{response.elapsed.total_seconds():.3f}s",
            "attempt": attempt + 1
        })
    
    def _process_ollama_response(self, response: requests.Response, model: str, 
                                attempt: int, max_retries: int) -> Optional[str]:
        """Ollamaレスポンスの処理"""
        if response.status_code == 200:
            response_data = response.json()
            response_text = response_data.get("response", "レスポンスがありません")
            self.log_debug("OLLAMA", "Ollama応答成功", {
                "response_length": len(response_text),
                "response_preview": response_text[:100] + "..." if len(response_text) > 100 else response_text,
                "final_attempt": attempt + 1
            })
            return response_text
        elif response.status_code == 404:
            error_msg = f"モデル '{model}' が見つかりません"
            self.log_debug("OLLAMA", error_msg)
            return f"Ollamaエラー: {error_msg}。利用可能なモデルを確認してください。"
        else:
            error_msg = f"HTTP {response.status_code}"
            self.log_debug("OLLAMA", f"HTTPエラー: {error_msg}")
            if attempt < max_retries:
                self.log_debug("OLLAMA", f"リトライします... ({attempt + 2}/{max_retries + 1})")
                return None
            return f"Ollamaエラー: {error_msg}"
    
    def _handle_timeout_error(self, error: Exception, attempt: int, max_retries: int, timeout: int) -> bool:
        """タイムアウトエラーの処理
        
        Returns:
            bool: リトライする場合True
        """
        error_msg = f"タイムアウト ({timeout}秒)"
        self.log_debug("OLLAMA", f"タイムアウトエラー: {error_msg}", {
            "timeout": timeout,
            "attempt": attempt + 1,
            "error": str(error)
        })
        if attempt < max_retries:
            self.log_debug("OLLAMA", f"タイムアウトによりリトライします... ({attempt + 2}/{max_retries + 1})")
            return True
        return False
    
    def _handle_request_error(self, error: Exception, attempt: int, max_retries: int) -> bool:
        """リクエストエラーの処理
        
        Returns:
            bool: リトライする場合True
        """
        error_msg = f"リクエストエラー: {str(error)}"
        self.log_debug("OLLAMA", error_msg, {
            "attempt": attempt + 1,
            "error_type": type(error).__name__
        })
        if attempt < max_retries:
            self.log_debug("OLLAMA", f"エラーによりリトライします... ({attempt + 2}/{max_retries + 1})")
            return True
        return False
    
    def process_message(self, message: str) -> Dict:
        """
        メッセージを処理（足し算の検出とOllamaチャット）
        
        メッセージ内の足し算パターンを検出し、MCPツールで計算を実行。
        その後、Ollamaと会話を行います。
        
        Args:
            message: ユーザーからのメッセージ
            
        Returns:
            Dict: {"calculation": 計算結果, "response": Ollama応答, "calculation_detected": bool}
        """
        # 足し算パターンを検出
        calculation_detected, calculation_result = self._detect_calculation(message)
        tools_result = calculation_result if calculation_detected else None
        
        # Ollamaとの会話を実行
        ollama_response = self._get_ollama_response(message, tools_result, calculation_detected)
        
        return {
            "calculation": tools_result,
            "response": ollama_response,
            "calculation_detected": calculation_detected
        }
    
    def _detect_calculation(self, message: str) -> Tuple[bool, Optional[str]]:
        """メッセージから足し算を検出
        
        Args:
            message: ユーザーメッセージ
            
        Returns:
            Tuple[bool, Optional[str]]: (検出フラグ, 計算結果)
        """
        add_pattern = r'(\d+(?:\.\d+)?)\s*\+\s*(\d+(?:\.\d+)?)'
        match = re.search(add_pattern, message)
        
        if match:
            a = float(match.group(1))
            b = float(match.group(2))
            return True, self.use_add_tool(a, b)
        
        return False, None
    
    def _get_ollama_response(self, message: str, tools_result: Optional[str], calculation_detected: bool) -> str:
        """Ollamaからの応答を取得
        
        Args:
            message: ユーザーメッセージ
            tools_result: 計算結果
            calculation_detected: 計算検出フラグ
            
        Returns:
            str: Ollamaからの応答
        """
        if calculation_detected:
            enhanced_prompt = self._create_calculation_prompt(message, tools_result)
            return self.chat_with_ollama(enhanced_prompt)
        else:
            return self.chat_with_ollama(message)
    
    def _create_calculation_prompt(self, message: str, tools_result: str) -> str:
        """計算用のプロンプトを作成
        
        Args:
            message: 元のメッセージ
            tools_result: 計算結果
            
        Returns:
            str: 強化されたプロンプト
        """
        return f"""ユーザーから足し算の計算依頼がありました: "{message}"

MCPツールで計算を実行し、以下の結果が得られました:
{tools_result}

この結果について、親しみやすく説明してください。計算が正確に行われたことを確認し、必要に応じて追加の情報や関連する話題を提供してください。"""
        


chatbot = MCPChatBot()


@app.route('/')
def index():
    return render_template('chat.html')


@app.route('/chat', methods=['POST'])
def chat():
    """
    チャットメッセージを処理するエンドポイント
    
    ユーザーからのメッセージを受け取り、足し算の検出と
    Ollamaとの会話を行って結果を返します。
    """
    try:
        data = request.get_json()
        message = data.get('message', '')
        
        # メッセージを処理（同期処理に変更）
        result = chatbot.process_message(message)
        
        return jsonify({
            "success": True,
            "calculation": result.get("calculation"),
            "response": result.get("response"),
            "calculation_detected": result.get("calculation_detected", False)
        })
    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


@app.route('/init')
def init_connection():
    """
    MCP接続を初期化するエンドポイント
    
    MCPサーバプロセスを起動し、HTTP接続を確立します。
    """
    try:
        success = chatbot.start_mcp_server()
        
        if success:
            return jsonify({
                "success": True,
                "server_url": chatbot.mcp_server_url,
                "process_id": chatbot.mcp_server_process.pid if chatbot.mcp_server_process else None
            })
        else:
            # 失敗時の詳細情報を取得
            error_info = "MCPサーバの起動に失敗しました"
            if chatbot.mcp_server_process and chatbot.mcp_server_process.poll() is not None:
                try:
                    stdout, stderr = chatbot.mcp_server_process.communicate(timeout=1)
                    if stderr:
                        error_info += f"\nエラー出力: {stderr[:500]}..."
                except:
                    pass
            
            return jsonify({
                "success": False, 
                "error": error_info
            }), 500
            
    except Exception as e:
        return jsonify({
            "success": False, 
            "error": f"予期しないエラー: {str(e)}"
        }), 500


@app.route('/status')
def status():
    """
    MCPサーバの状態を確認するエンドポイント
    
    MCPサーバが起動しているかどうかを確認します。
    """
    try:
        if chatbot.mcp_connected:
            # ヘルスチェック
            response = requests.get(f"{chatbot.mcp_server_url}/tools", timeout=3)
            if response.status_code == 200:
                tools = response.json().get("tools", [])
                return jsonify({
                    "connected": True,
                    "server_url": chatbot.mcp_server_url,
                    "tools_count": len(tools),
                    "tools": tools
                })
        
        return jsonify({"connected": False})
    except Exception as e:
        return jsonify({"connected": False, "error": str(e)})


@app.route('/ollama-status')
def ollama_status():
    """
    Ollamaサーバの状態確認エンドポイント
    
    利用可能なモデルと接続状況を返します。
    """
    status = chatbot.check_ollama_status()
    return jsonify(status)


@app.route('/system-status')  
def system_status():
    """
    システム全体の状態確認エンドポイント
    
    MCP、Ollama両方の状態をまとめて取得します。
    """
    mcp_status = {"connected": chatbot.mcp_connected}
    if chatbot.mcp_connected:
        try:
            tools_url = f"{chatbot.mcp_server_url}/tools"
            chatbot.log_debug("MCP", f"GET {tools_url} - システム状態確認", {
                "method": "GET",
                "url": tools_url
            })
            
            response = requests.get(tools_url, timeout=3)
            
            chatbot.log_debug("MCP", f"RESPONSE {tools_url} - HTTP {response.status_code}", {
                "method": "GET",
                "url": tools_url,
                "status_code": response.status_code
            })
            
            if response.status_code == 200:
                tools = response.json().get("tools", [])
                mcp_status.update({
                    "server_url": chatbot.mcp_server_url,
                    "tools_count": len(tools)
                })
        except Exception as e:
            chatbot.log_debug("MCP", f"システム状態確認エラー: {str(e)}")
            mcp_status["connected"] = False
    
    ollama_status = chatbot.check_ollama_status()
    
    return jsonify({
        "mcp": mcp_status,
        "ollama": ollama_status,
        "timestamp": time.time()
    })


@app.route('/debug-mode', methods=['POST'])
def toggle_debug_mode():
    """デバッグモードの切り替え"""
    data = request.get_json()
    enabled = data.get('enabled', False)
    
    # ログ出力（モード変更前）
    if enabled:
        print(f"[SYSTEM] デバッグモード有効化要求: POST /debug-mode")
    else:
        print(f"[SYSTEM] デバッグモード無効化要求: POST /debug-mode")
    
    chatbot.debug_mode = enabled
    
    if enabled:
        chatbot.log_debug("SYSTEM", "POST /debug-mode - デバッグモードが有効になりました", {
            "debug_mode": True,
            "endpoint": "/debug-mode"
        })
    else:
        print("デバッグモードが無効になりました")
    
    return jsonify({
        "success": True,
        "debug_mode": chatbot.debug_mode
    })


@socketio.on('connect')
def handle_connect():
    """WebSocket接続時の処理"""
    chatbot.log_debug("SYSTEM", f"WebSocket /socket.io/ - クライアント接続: {request.sid}", {
        "event": "connect",
        "client_id": request.sid,
        "endpoint": "/socket.io/"
    })
    emit('debug_log', {
        "timestamp": datetime.now().strftime("%H:%M:%S.%f")[:-3],
        "category": "SYSTEM",
        "message": "WebSocket /socket.io/ - デバッグログ接続完了",
        "data": {"client_id": request.sid, "endpoint": "/socket.io/"}
    })


@socketio.on('disconnect')
def handle_disconnect():
    """WebSocket切断時の処理"""
    print(f"WebSocketクライアント切断: {request.sid}")


def main() -> None:
    """
    Webアプリケーションを起動
    
    指定されたポートでFlaskアプリケーションを開始します。
    アプリケーション終了時にMCPサーバプロセスも停止します。
    """
    config = Config()
    
    try:
        print(f"Starting Web Chat Client on http://{config.HOST}:{config.PORT}")
        print("Access URLs:")
        print(f"  - Local: http://localhost:{config.PORT}") 
        print(f"  - Network: http://[your-ip]:{config.PORT}")
        print(f"MCP Server will be available on {config.MCP_SERVER_URL}")
        print("WebSocket Debug Logs available at /debug")
        
        socketio.run(
            app, 
            debug=config.DEBUG, 
            host=config.HOST, 
            port=config.PORT
        )
    except KeyboardInterrupt:
        print("\nアプリケーションを終了します...")
    finally:
        # アプリ終了時にMCPサーバも停止
        chatbot.stop_mcp_server()


if __name__ == '__main__':
    main()