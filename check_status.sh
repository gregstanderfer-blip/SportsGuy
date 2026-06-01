#!/bin/bash
# ============================================================
#  check_status.sh
#  Shows whether sportsguysimage.py is running and prints
#  the latest activity from its log file.
#
#  Run anytime from Terminal:
#    bash /Users/gregorystanderfer/Documents/VisualCode/check_status.sh
# ============================================================

LOG_FILE="/Users/gregorystanderfer/Documents/VisualCode/logs/sportsguysimage.log"
ERR_FILE="/Users/gregorystanderfer/Documents/VisualCode/logs/sportsguysimage_error.log"
AGENT_LABEL="com.gregorystanderfer.sportsguysimage"

echo ""
echo "============================================"
echo "  SportsGuys Image — Status Check"
echo "  $(date)"
echo "============================================"
echo ""

# --- Agent running? ---
echo "[ AGENT STATUS ]"
if launchctl list | grep -q "$AGENT_LABEL"; then
    PID=$(launchctl list | grep "$AGENT_LABEL" | awk '{print $1}')
    echo "  ✅  Running  (PID: $PID)"
else
    echo "  ❌  NOT running"
    echo "     To start: launchctl load ~/Library/LaunchAgents/$AGENT_LABEL.plist"
fi

echo ""

# --- Last 30 lines of output log ---
echo "[ RECENT OUTPUT (last 30 lines) ]"
if [ -f "$LOG_FILE" ]; then
    echo ""
    tail -30 "$LOG_FILE"
else
    echo "  (No output log yet — the script may not have run yet)"
fi

echo ""

# --- Error log ---
echo "[ RECENT ERRORS (last 10 lines) ]"
if [ -f "$ERR_FILE" ] && [ -s "$ERR_FILE" ]; then
    tail -10 "$ERR_FILE"
else
    echo "  (No errors logged — all good!)"
fi

echo ""
echo "============================================"
echo "  Full logs:"
echo "    Output → $LOG_FILE"
echo "    Errors → $ERR_FILE"
echo ""
echo "  To stop the agent:"
echo "    launchctl unload ~/Library/LaunchAgents/$AGENT_LABEL.plist"
echo "============================================"
echo ""
