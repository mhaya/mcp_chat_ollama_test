#!/usr/bin/env python3
"""
MCPサーバ起動デバッグスクリプト

Webクライアントと同じ方法でMCPサーバを起動し、
詳細なログを確認するためのデバッグスクリプト。
"""

import subprocess
import time
import requests
import sys


def debug_mcp_startup():
    """MCPサーバ起動のデバッグ"""
    print("=== MCP サーバ起動デバッグ ===\n")
    
    try:
        print("1. MCPサーバプロセスを起動中...")
        process = subprocess.Popen(
            ["python", "/home/mhaya/mcp/mcp_add_server.py"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1
        )
        
        print(f"   プロセスID: {process.pid}")
        
        # サーバの起動を段階的に待機
        max_retries = 10
        for i in range(max_retries):
            time.sleep(1)
            
            # プロセスが終了していないかチェック
            poll_result = process.poll()
            if poll_result is not None:
                stdout, stderr = process.communicate()
                print(f"   ✗ MCPサーバプロセスが予期せず終了しました (終了コード: {poll_result})")
                print(f"   STDOUT:\n{stdout}")
                print(f"   STDERR:\n{stderr}")
                return False
            
            # ヘルスチェック
            try:
                print(f"   ヘルスチェック試行 {i+1}...")
                response = requests.get("http://localhost:8000/tools", timeout=2)
                if response.status_code == 200:
                    data = response.json()
                    print(f"   ✓ MCPサーバが正常に起動しました ({i+1}秒後)")
                    print(f"   利用可能なツール: {len(data['tools'])}個")
                    
                    # サーバを停止
                    print("\n2. MCPサーバを停止中...")
                    process.terminate()
                    process.wait()
                    print("   ✓ MCPサーバを停止しました")
                    
                    return True
                else:
                    print(f"   ヘルスチェック失敗: HTTP {response.status_code}")
                    
            except requests.exceptions.RequestException as e:
                print(f"   接続試行中... ({type(e).__name__})")
                continue
        
        print("   ✗ MCPサーバのヘルスチェック失敗: タイムアウト")
        
        # プロセスの状態を確認
        if process.poll() is None:
            print("   プロセスはまだ実行中です。手動で停止します...")
            process.terminate()
            process.wait()
        
        return False
        
    except Exception as e:
        print(f"   ✗ 予期しないエラー: {e}")
        return False


if __name__ == "__main__":
    success = debug_mcp_startup()
    print(f"\n=== デバッグ完了 (結果: {'成功' if success else '失敗'}) ===")
    sys.exit(0 if success else 1)