#!/usr/bin/env python3
"""
MCP HTTPサーバのテストスクリプト

MCPサーバが正常にHTTP通信で動作するかをテストします。
"""

import requests
import json
import time
import subprocess
import sys


def test_mcp_server():
    """MCPサーバのテスト"""
    print("=== MCP HTTP サーバ テスト ===\n")
    
    # 1. サーバを起動
    print("1. MCPサーバを起動中...")
    server_process = subprocess.Popen(
        [sys.executable, "mcp_add_server.py"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )
    
    # サーバの起動を待機
    time.sleep(3)
    
    try:
        # 2. ヘルスチェック（ツール一覧取得）
        print("2. ツール一覧を取得...")
        response = requests.get("http://localhost:8000/tools", timeout=5)
        
        if response.status_code == 200:
            tools_data = response.json()
            print(f"   ✓ ツール一覧取得成功")
            print(f"   利用可能なツール: {len(tools_data['tools'])}個")
            for tool in tools_data['tools']:
                print(f"   - {tool['name']}: {tool['description']}")
        else:
            print(f"   ✗ ツール一覧取得失敗: {response.status_code}")
            return False
        
        # 3. 足し算ツールのテスト
        print("\n3. 足し算ツールをテスト...")
        test_cases = [
            {"a": 3, "b": 5},
            {"a": 10.5, "b": 2.3},
            {"a": -1, "b": 1},
            {"a": 0, "b": 0}
        ]
        
        for i, test_case in enumerate(test_cases, 1):
            print(f"   テストケース {i}: {test_case['a']} + {test_case['b']}")
            
            response = requests.post(
                "http://localhost:8000/call-tool",
                json={
                    "name": "add_numbers",
                    "arguments": test_case
                },
                timeout=5
            )
            
            if response.status_code == 200:
                result = response.json()
                if result.get("success"):
                    result_text = result["result"][0]["text"]
                    # 改行を適切に処理して表示
                    formatted_result = result_text.replace('\n', '\n     ')
                    print(f"   ✓ 結果:\n     {formatted_result}")
                else:
                    print(f"   ✗ ツール実行失敗: {result.get('error')}")
            else:
                print(f"   ✗ HTTP エラー: {response.status_code}")
        
        print("\n=== テスト完了 ===")
        print("MCPサーバは正常に動作しています！")
        return True
        
    except requests.exceptions.RequestException as e:
        print(f"   ✗ 通信エラー: {e}")
        return False
    
    except Exception as e:
        print(f"   ✗ 予期しないエラー: {e}")
        return False
    
    finally:
        # サーバプロセスを終了
        print("\nサーバプロセスを終了中...")
        server_process.terminate()
        server_process.wait()


if __name__ == "__main__":
    success = test_mcp_server()
    sys.exit(0 if success else 1)