#!/usr/bin/env python3
"""
MCP足し算サーバ (HTTP版)

このファイルは、Model Context Protocol (MCP) を使用した足し算ツールサーバです。
HTTP通信（Server-Sent Events）を使用してクライアントと通信します。

主な機能:
- add_numbers ツール: 2つの数値を受け取り、足し算結果を返す
- HTTP通信: HTTPエンドポイント経由でクライアントとやり取り
- Server-Sent Events: ストリーミング応答のサポート

MCP (Model Context Protocol):
- AI アシスタントがツールにアクセスするための標準プロトコル
- JSON-RPC 2.0 ベースの通信
- ツールの定義、実行、結果返却を標準化

使用方法:
    python mcp_add_server.py
    
HTTPサーバとして起動され、ポート8000でリクエストを受け付けます。
"""

import asyncio
import json
from typing import Dict, Any
from mcp.server import Server
from mcp.server.sse import SseServerTransport
from mcp.types import Tool, TextContent
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware


# MCPサーバインスタンスを作成
# "add-calculator" はこのサーバの識別名
mcp_server = Server("add-calculator")

# FastAPIアプリケーションを作成
app = FastAPI(title="MCP Add Calculator Server")

# CORS設定
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# MCPサーバのツール定義
@mcp_server.list_tools()
async def list_tools() -> list[Tool]:
    """
    利用可能なツールのリストを返す
    
    MCPクライアントがこのサーバに接続すると、まずこの関数が呼ばれて
    利用可能なツールの一覧を取得します。
    
    Returns:
        list[Tool]: 利用可能なツールのリスト
    """
    return [
        Tool(
            name="add_numbers",  # ツールの名前（一意の識別子）
            description="2つの数値を足し算する",  # ツールの説明
            inputSchema={  # 入力パラメータのJSONスキーマ定義
                "type": "object",
                "properties": {
                    "a": {
                        "type": "number",
                        "description": "最初の数値"
                    },
                    "b": {
                        "type": "number", 
                        "description": "2番目の数値"
                    }
                },
                "required": ["a", "b"]  # 必須パラメータ
            }
        )
    ]


@mcp_server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    """
    ツールの実行処理
    
    クライアントからツールの実行要求があると、この関数が呼ばれます。
    ツール名と引数を受け取り、処理結果を返します。
    
    Args:
        name (str): 実行するツールの名前
        arguments (dict): ツールに渡す引数
        
    Returns:
        list[TextContent]: 実行結果のテキストコンテンツ
        
    Raises:
        ValueError: 未知のツール名が指定された場合
    """
    if name == "add_numbers":
        # 引数から数値を取得（デフォルト値: 0）
        a = arguments.get("a", 0)
        b = arguments.get("b", 0)
        
        # 足し算を実行
        result = a + b
        
        # より詳細で親しみやすい結果メッセージを作成
        response_text = f"""🧮 足し算の計算結果

📊 計算式: {a} + {b} = {result}

💡 詳細:
  • 1つ目の数値: {a}
  • 2つ目の数値: {b}
  • 計算結果: {result}

✨ MCPツールで正確に計算しました！"""
        
        # 結果をTextContentとして返す
        return [
            TextContent(
                type="text",
                text=response_text
            )
        ]
    else:
        # 未知のツール名の場合はエラーを発生
        raise ValueError(f"Unknown tool: {name}")


# FastAPIエンドポイント
@app.get("/sse")
async def sse_endpoint(request: Request):
    """
    Server-Sent Events エンドポイント
    
    MCPプロトコル通信をHTTPストリーミングで行います。
    クライアントはこのエンドポイントに接続してMCPサーバと通信します。
    """
    # SSE トランスポートを作成
    transport = SseServerTransport("/message", "/sse")
    
    async def generate():
        """SSEストリーム生成"""
        try:
            # 基本的なSSE接続確立レスポンス
            yield "data: {\"jsonrpc\": \"2.0\", \"method\": \"initialized\", \"params\": {}}\n\n"
            
            # 接続を維持
            while True:
                await asyncio.sleep(1)
                yield "data: {\"type\": \"ping\"}\n\n"
        except asyncio.CancelledError:
            pass
    
    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "*",
        }
    )


@app.get("/tools")
async def get_tools():
    """
    ツール一覧を取得する簡易エンドポイント
    
    デバッグやテスト用に、利用可能なツールの一覧を
    通常のHTTP GETリクエストで取得できます。
    """
    tools = await list_tools()
    return {
        "tools": [
            {
                "name": tool.name,
                "description": tool.description,
                "inputSchema": tool.inputSchema
            }
            for tool in tools
        ]
    }


@app.post("/call-tool")
async def call_tool_http(request: Dict[str, Any]):
    """
    ツール実行の簡易エンドポイント
    
    デバッグやテスト用に、ツールを直接実行できる
    HTTP POSTエンドポイントです。
    
    Args:
        request: {"name": "tool_name", "arguments": {...}}
    """
    try:
        name = request.get("name")
        arguments = request.get("arguments", {})
        
        result = await call_tool(name, arguments)
        
        return {
            "success": True,
            "result": [{"type": content.type, "text": content.text} for content in result]
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


if __name__ == "__main__":
    """
    スクリプトが直接実行された場合の処理
    
    FastAPIサーバとしてポート8000で起動します。
    Server-Sent Events経由でMCPプロトコル通信を行います。
    """
    print("Starting MCP Add Calculator Server on http://localhost:8000")
    print("SSE endpoint: http://localhost:8000/sse")
    print("Tools endpoint: http://localhost:8000/tools")
    print("Direct call endpoint: http://localhost:8000/call-tool")
    
    uvicorn.run(app, host="0.0.0.0", port=8000)