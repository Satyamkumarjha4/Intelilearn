#!/bin/sh
# usage: run_check.sh '<tsx code>'  -- runs the project's sandbox/scripts/check.mjs on the code (offline, read-only)
SB="/home/satyamkumarjha/WebDev/Lesson Crafter/sandbox"
node -e 'process.stdout.write(JSON.stringify({mode:"code",code:process.argv[1],required:["Interactive_x"],components:[],assetIds:[]}))' "$1" | (cd "$SB" && node scripts/check.mjs)
echo
