#!/bin/sh
# Usage: sh scripts/smoke_test.sh path/to/image.jpg   (stack must be running)
set -e
B=http://localhost:8080/api
U=smoke$(date +%s)
curl -sf -X POST $B/auth/register -H 'Content-Type: application/json' -d "{\"username\":\"$U\",\"password\":\"secret123\"}"
T=$(curl -sf -X POST $B/auth/login -d "username=$U&password=secret123" | sed 's/.*"access_token":"\([^"]*\)".*/\1/')
curl -sf -X POST $B/predict -H "Authorization: Bearer $T" -F "file=@$1"
echo; echo "SMOKE TEST OK"
