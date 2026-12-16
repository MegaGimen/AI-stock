#!/bin/bash
# Keeps an SSH tunnel to the vLLM server on the rented GPU box, reconnecting forever.
# Listens on 127.0.0.1:18000 (host tests) and on the Docker bridge 172.17.0.1:18000 (the proxy containers of
# provider "local" runs reach it as host.docker.internal:18000).
# Usage: tools/gpu_tunnel.sh [user@host] [ssh port]   (run in tmux: tmux new -d -s gpu-tunnel tools/gpu_tunnel.sh)
HOST=${1:-root@n1.us.clorecloud.net}
PORT=${2:-1442}
BRIDGE=$(docker network inspect bridge -f '{{(index .IPAM.Config 0).Gateway}}' 2>/dev/null || echo 172.17.0.1)
while true; do
  echo "$(date -u '+%F %T') connecting $HOST:$PORT (bridge $BRIDGE)"
  ssh -o IdentitiesOnly=yes -i ~/.ssh/nosana_gpu -p "$PORT" -o ExitOnForwardFailure=yes \
      -o ServerAliveInterval=15 -o ServerAliveCountMax=3 -N \
      -L 127.0.0.1:18000:127.0.0.1:8000 -L "$BRIDGE":18000:127.0.0.1:8000 "$HOST"
  echo "$(date -u '+%F %T') tunnel exited ($?), retrying in 5 s"
  sleep 5
done
