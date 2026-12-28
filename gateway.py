"""
统一公网网关（单端口多应用）

背景：同一沙箱只能有一个生效的 artifact release（一个公网域名）。为让 QuantLab 与 ChainLens
同时可访问，网关监听一个端口，按路径前缀分流：
  /chainlens/*  -> ChainLens 后端 (127.0.0.1:8001)
  /*            -> QuantLab 后端 (127.0.0.1:8000)

特性：
- 透传查询串、请求头、请求体、响应头与状态码（含重定向）
- 流式转发，避免大响应占用内存
- 剔除 hop-by-hop 头，避免协议层冲突
- /chainlens 无尾斜杠时 307 到 /chainlens/，保证前端相对路径正确
"""
import os
import httpx
from fastapi import FastAPI, Request
from fastapi.responses import Response, StreamingResponse, RedirectResponse

QUANTLAB = os.environ.get("GATEWAY_UPSTREAM_QUANTLAB", "http://127.0.0.1:8000")
CHAINLENS = os.environ.get("GATEWAY_UPSTREAM_CHAINLENS", "http://127.0.0.1:8001")
PREFIX = "/chainlens"
TIMEOUT = httpx.Timeout(180.0, connect=10.0)

app = FastAPI(title="Gateway", docs_url=None, redoc_url=None, openapi_url=None)
client = httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=False)

HOP_BY_HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
              "te", "trailers", "transfer-encoding", "upgrade", "content-length", "host"}


def pick_upstream(path: str):
    """返回 (upstream_base, forwarded_path, is_chainlens)。"""
    if path == PREFIX:
        return CHAINLENS, "/", True
    if path.startswith(PREFIX + "/"):
        return CHAINLENS, path[len(PREFIX):] or "/", True
    return QUANTLAB, path or "/", False


@app.get("/_gateway/health")
async def gateway_health():
    out = {"gateway": "ok"}
    for name, base in (("quantlab", QUANTLAB), ("chainlens", CHAINLENS)):
        try:
            r = await client.get(base + "/api/health", timeout=8.0)
            out[name] = r.status_code
        except Exception as e:
            out[name] = f"down: {type(e).__name__}"
    return out


@app.api_route("/{full_path:path}",
               methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"])
async def proxy(full_path: str, request: Request):
    path = "/" + full_path
    # /chainlens -> /chainlens/（保留查询串）
    if path == PREFIX:
        qs = request.url.query
        return RedirectResponse(PREFIX + "/" + ("?" + qs if qs else ""), status_code=307)

    base, fwd_path, _ = pick_upstream(path)
    url = base + fwd_path
    if request.url.query:
        url += "?" + request.url.query

    headers = {k: v for k, v in request.headers.items() if k.lower() not in HOP_BY_HOP}
    body = await request.body()

    try:
        req = client.build_request(request.method, url, headers=headers, content=body)
        resp = await client.send(req, stream=True)
    except Exception as e:
        return Response(content=f"upstream error: {type(e).__name__}",
                        status_code=502, media_type="text/plain; charset=utf-8")

    resp_headers = {k: v for k, v in resp.headers.items() if k.lower() not in HOP_BY_HOP}
    # 重定向 Location 若是上游绝对地址，改写回网关路径，避免跳出公网域名
    loc = resp_headers.get("location")
    if loc and loc.startswith(base):
        tail = loc[len(base):]
        resp_headers["location"] = (PREFIX + tail) if tail.startswith("/") and base == CHAINLENS else tail

    async def stream():
        try:
            async for chunk in resp.aiter_raw():
                yield chunk
        finally:
            await resp.aclose()

    return StreamingResponse(stream(), status_code=resp.status_code, headers=resp_headers)
