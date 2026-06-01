#!/bin/bash
# ============================================================
#  install_agent.sh
#  Sets up sportsguysimage.py to run automatically in the
#  background via macOS LaunchAgent.
#
#  Run once from Terminal:
#    bash /Users/gregorystanderfer/Documents/VisualCode/install_agent.sh
# ============================================================

set -e

PLIST_NAME="com.gregorystanderfer.sportsguysimage.plist"
PLIST_SRC="/Users/gregorystanderfer/Documents/VisualCode/$PLIST_NAME"
PLIST_DEST="$HOME/Library/LaunchAgents/$PLIST_NAME"
LOG_DIR="/Users/gregorystanderfer/Documents/VisualCode/logs"

echo ""
echo "============================================"
echo "  SportsGuys Image Agent — Installer"
echo "============================================"
echo ""

# 1. Create the logs directory
echo "→ Creating log directory at $LOG_DIR..."
mkdir -p "$LOG_DIR"
echo "  Done."

# 2. Copy the plist into LaunchAgents
echo "→ Copying plist to ~/Library/LaunchAgents/..."
cp "$PLIST_SRC" "$PLIST_DEST"
echo "  Done."

# 3. Unload if already loaded (ignore error if not loaded)
echo "→ Unloading any existing agent (if running)..."
launchctl unload "$PLIST_DEST" 2>/dev/null || true

# 4. Load and start the agent
echo "→ Loading and starting the agent..."
launchctl load "$PLIST_DEST"
echo "  Done."

# 5. Verify it's running
echo ""
echo "→ Checking agent status..."
sleep 2
if launchctl list | grep -q "com.gregorystanderfer.sportsguysimage"; then
    echo "  ✅  Agent is RUNNING!"
else
    echo "  ⚠️   Agent loaded but may not have started yet — check the error log."
fi

echo ""
echo "============================================"
echo "  Setup complete!"
echo ""
echo "  Log files:"
echo "    Output → $LOG_DIR/sportsguysimage.log"
echo "    Errors → $LOG_DIR/sportsguysimage_error.log"
echo ""
echo "  To check status anytime, run:"
echo "    bash /Users/gregorystanderfer/Documents/VisualCode/check_status.sh"
echo ""
echo "  To stop the agent:"
echo "    launchctl unload ~/Library/LaunchAgents/$PLIST_NAME"
echo ""
echo "  To start it again:"
echo "    launchctl load ~/Library/LaunchAgents/$PLIST_NAME"
echo "============================================"
echo ""
