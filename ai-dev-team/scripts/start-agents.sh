#!/bin/bash
echo "Starting backend worker on port 4001..."
bash "$(dirname "$0")/backend-worker.sh" &

echo "Starting tests worker on port 4002..."
bash "$(dirname "$0")/tests-worker.sh" &

echo "Both MCP workers are running. Press Ctrl+C to stop."
wait
