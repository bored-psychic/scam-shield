#!/usr/bin/env bash
# Build "Scam Shield.app" in /Applications (or ~/Applications if /Applications is not writable), with the Scam Shield icon
# (scripts/mac/AppIcon.icns). It replaces the earlier launcher that opened Terminal and ran ./run.sh. Run once; again only if the repo moves.
# Opening the app starts the server (scamshield_start.sh), opens the site in the browser and shows a small window with
# "Open in browser" and "Stop Scam Shield". Closing that window with Stop shuts the server and the extension chat helper down.
# The first start sets up .venv and the frontend packages by itself (scamshield_start.sh), so it can take several minutes; the app waits up to an hour.
# Run this script again after changing it (and if the repo moves).
set -eu
cd "$(dirname "$0")/.."
REPO=$(pwd)
DEST=/Applications
[ -w "$DEST" ] || { DEST="$HOME/Applications"; mkdir -p "$DEST"; }
APP="$DEST/Scam Shield.app"
tmp=$(mktemp -d)
src="$tmp/scamshield.applescript"
cat >"$src" <<APPLESCRIPT
set repo to "$REPO"
set url_ to "http://127.0.0.1:8765"
display notification "Starting. The first start sets everything up and can take several minutes." with title "Scam Shield"
try
	with timeout of 3600 seconds
		set out to do shell script quoted form of (repo & "/scripts/scamshield_start.sh")
	end timeout
on error errText
	display dialog "Scam Shield could not start." & return & return & errText buttons {"OK"} default button 1 with icon stop with title "Scam Shield"
	return
end try
my openSite(url_)
repeat
	set choice to button returned of (display dialog "Scam Shield is running on this Mac." & return & url_ & return & return & out buttons {"Stop Scam Shield", "Open in browser"} default button 2 with title "Scam Shield" giving up after 86400)
	if choice is "Open in browser" then
		my openSite(url_)
	else if choice is "Stop Scam Shield" then
		do shell script quoted form of (repo & "/scripts/scamshield_stop.sh")
		exit repeat
	end if
end repeat

on openSite(u)
	try
		do shell script "open -a 'Google Chrome' " & quoted form of u
	on error
		open location u
	end try
end openSite
APPLESCRIPT
rm -rf "$APP"
osacompile -o "$APP" "$src"
rm -rf "$tmp"
cp "$REPO/scripts/mac/AppIcon.icns" "$APP/Contents/Resources/applet.icns"   # the Scam Shield icon instead of the script icon
touch "$APP"   # so Finder and the Dock pick up the new icon
chmod +x "$REPO/scripts/scamshield_start.sh" "$REPO/scripts/scamshield_stop.sh"
echo "made $APP"
