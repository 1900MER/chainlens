#!/bin/bash
# 公网网关自启动：拉起两个后端并持续看护，再启动网关（8002）
# QuantLab -> 127.0.0.1:8000   ChainLens -> 127.0.0.1:8001   网关 -> 0.0.0.0:8002
set -u

backend_port_open() {
  local port="$1"
  ss -ltn 2>/dev/null | grep -qE "[:.]${port}([[:space:]]|$)"
}

start_backend() {
  local dir="$1" port="$2" log="$3"
  if backend_port_open "$port"; then
    echo "[skip] ${port} 已在监听"
    return 0
  fi
  mkdir -p "$(dirname "$log")"
  (
    cd "$dir" || exit 1
    nohup python3.11 -m uvicorn main:app --host 0.0.0.0 --port "$port" >>"$log" 2>&1 &
    echo "$!" > "/tmp/chainlens-service-${port}.pid"
  )
  echo "[start] $dir -> $port"
}

# 看护两个后端：进程退出、端口关闭后自动重新拉起，避免网关只剩 502。
watch_backends() {
  while true; do
    sleep 5
    if ! backend_port_open 8000; then
      echo "[watch] $(date '+%F %T') 8000 已退出，正在重启 QuantLab"
      start_backend /workspace/quant-stack/backend 8000 /tmp/quantlab-backend.log
    fi
    if ! backend_port_open 8001; then
      echo "[watch] $(date '+%F %T') 8001 已退出，正在重启 ChainLens"
      start_backend /workspace/chainlens/backend 8001 /tmp/chainlens-backend.log
    fi
  done
}

start_backend /workspace/quant-stack/backend 8000 /tmp/quantlab-backend.log
start_backend /workspace/chainlens/backend 8001 /tmp/chainlens-backend.log

# 等两个后端就绪（最多 40s）
for i in $(seq 1 20); do
  a=$(curl -s -o /dev/null -w "%{http_code}" --max-time 2 http://127.0.0.1:8000/api/health 2>/dev/null)
  b=$(curl -s -o /dev/null -w "%{http_code}" --max-time 2 http://127.0.0.1:8001/api/health 2>/dev/null)
  if [ "$a" = "200" ] && [ "$b" = "200" ]; then
    echo "[ready] 两个后端均就绪"
    break
  fi
  sleep 2
done

watch_backends &
cd /workspace/chainlens || exit 1
exec python3.11 -m uvicorn gateway:app --host 0.0.0.0 --port 8002
