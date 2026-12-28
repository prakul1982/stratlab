#!/bin/bash
# Keeps the trader's Mac online.
#   bash wifi.sh        report on the Wi-Fi, stop the Mac sleeping on power, install the watcher (once a minute)
#   bash wifi.sh watch  one check (run by launchd): reconnects dead Wi-Fi, opens the login page when there is one
# It changes no DNS, proxy or saved network: a shared Wi-Fi's login page often needs the network's own DNS.
set -u
DIR="${WIFI_DIR:-$HOME/stratlab-trader}"; LOG="$DIR/wifi.log"; COUNT="$DIR/.wifi_fails"; SHOWN="$DIR/.wifi_login"
LABEL=studio.stratlab.wifi
PAGE=http://captive.apple.com/hotspot-detect.html
say() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$LOG"; }
dev() { networksetup -listallhardwareports | awk '/Hardware Port: Wi-Fi/{getline; print $2; exit}'; }

online() {      # yes | login | no
  local body
  body=$(curl -s -m 8 "$PAGE" 2>/dev/null) || { echo no; return; }
  case "$body" in *Success*) echo yes ;; *) echo login ;; esac
}

watch() {
  local n now last
  n=$(cat "$COUNT" 2>/dev/null || echo 0)
  case "$(online)" in
    yes)
      [ "$n" -gt 0 ] && say "back online after $n failed checks"
      echo 0 > "$COUNT"; rm -f "$SHOWN" ;;
    login)
      echo $((n + 1)) > "$COUNT"
      now=$(date +%s); last=$(cat "$SHOWN" 2>/dev/null || echo 0)
      if [ $((now - last)) -ge 1800 ]; then      # at most every 30 minutes
        echo "$now" > "$SHOWN"; say "the Wi-Fi wants a login: opened its page"
        open "$PAGE"
        osascript -e 'display notification "Sign in to the Wi-Fi: the trading bot is offline" with title "Trading bot"'
      fi ;;
    no)
      n=$((n + 1)); echo "$n" > "$COUNT"
      if [ "$n" -eq 3 ] || [ $((n % 10)) -eq 0 ]; then
        say "no internet for $n checks: turning the Wi-Fi off and on"
        networksetup -setairportpower "$(dev)" off; sleep 5; networksetup -setairportpower "$(dev)" on
      fi ;;
  esac
}

setup() {
  local d me plist
  d=$(dev); me="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"; plist="$HOME/Library/LaunchAgents/$LABEL.plist"
  mkdir -p "$DIR" "$HOME/Library/LaunchAgents"
  echo "== Internet now: $(online)   (yes / login = sign-in page / no)"
  echo "== Wi-Fi $d"; networksetup -getinfo "Wi-Fi" | grep -E "IP address|Router|Subnet"
  system_profiler SPAirPortDataType 2>/dev/null | awk '/Current Network Information/{f=1} /Other Local Wi-Fi/{exit} f' | grep -E "Channel|Security|Signal|Transmit"
  echo "== DNS";  networksetup -getdnsservers "Wi-Fi"
  echo "== Proxy or VPN in the way (blank = none)"; scutil --proxy | grep -E "Enable : 1"; scutil --nc list | grep Connected
  echo "== Router and internet, 10 pings each"
  ping -c 10 -i 0.3 -q "$(route -n get default 2>/dev/null | awk '/gateway/{print $2}')" | tail -2
  ping -c 10 -i 0.3 -q 1.1.1.1 | tail -2
  echo "== Saved networks (the Mac can jump to any of these)"; networksetup -listpreferredwirelessnetworks "$d" | tail -n +2
  echo; echo "== No sleep while on power (type the Mac's password; nothing shows as you type)"
  sudo pmset -c sleep 0 disksleep 0 tcpkeepalive 1 && echo "done"
  cat > "$plist" <<P
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>$LABEL</string>
<key>ProgramArguments</key><array><string>/bin/bash</string><string>$me</string><string>watch</string></array>
<key>StartInterval</key><integer>60</integer><key>RunAtLoad</key><true/>
</dict></plist>
P
  launchctl unload "$plist" 2>/dev/null
  launchctl load -w "$plist" && echo "== Watcher installed; its log is $LOG"
}

if [ "${1:-}" = watch ]; then watch; else setup; fi
