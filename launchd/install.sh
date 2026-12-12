#!/bin/bash
# Install the launchd jobs for this checkout (macOS). Uses your current PATH so claude, git and python3 are found.
cd "$(dirname "$0")/.." || exit 1
REPO="$(pwd)"
mkdir -p ~/Library/LaunchAgents
for f in launchd/*.plist; do
  dest=~/Library/LaunchAgents/$(basename "$f")
  sed "s#__REPO__#$REPO#g; s#__PATH__#$PATH#g" "$f" > "$dest"
  launchctl unload "$dest" 2>/dev/null
  launchctl load "$dest" && echo "loaded $(basename "$f")"
done
