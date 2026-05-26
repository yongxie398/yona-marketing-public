@echo off
cd /d "e:\workspaces\ai_revenue_agent\yona-marketing\backend"
python test_simple.py > test_output.txt 2>&1
type test_output.txt
pause
