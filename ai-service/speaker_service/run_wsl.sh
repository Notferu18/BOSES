#!/usr/bin/env bash
# Start the real speaker service (leave this window open).
source ~/boses-spk/bin/activate
cd /mnt/c/BOSES/ai-service/speaker_service
uvicorn server:app --host 127.0.0.1 --port 8002
