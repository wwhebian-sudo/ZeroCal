#!/usr/bin/env bash
cd /home/hebian/ZeroCal
# Stop any stray previous instance so two copies never fight over /dev/fb0
pkill -f "python3 /home/hebian/ZeroCal/main.py" 2>/dev/null || true
sleep 0.1
exec python3 /home/hebian/ZeroCal/main.py --fb >> /tmp/zerocal.log 2>&1
