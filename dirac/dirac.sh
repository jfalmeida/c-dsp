#!/bin/bash
# Runs the official minidsp_dirac with its USB going through usbnet.
#   ./dirac.sh fake       simulated DSP: shows that the program loads the piece and talks through it. Dirac Live will not accept it
#   ./dirac.sh usb        the DSP on the USB of this Mac, through usbnet and usbhost. Close the plugin and dsp_lab.py first
#   ./dirac.sh ADDRESS    the DSP behind an ESP32 at that address: press "Measure with Dirac Live" in the app, before or after
#   ./dirac.sh usb open   also opens Dirac Live, and ends when it is closed. This is what the button in the app does. ADDRESS open does it too
# Works on a copy, in build/. The copy is signed again on this Mac, because the original does not let anything be loaded into it. The plugin in
# Applications is not changed. PLUGIN=path/to/C-DSP-8x12-DL.app if it is not in Applications.
set -u
cd "$(dirname "$0")" || exit 1
mode=${1:-}
[ -z "$mode" ] && { sed -n '2,8s/^# \{0,1\}//p' "$0"; exit 1; }
[ "$(uname)" = Darwin ] || { echo "This only runs on a Mac."; exit 1; }
xcode-select -p >/dev/null 2>&1 || { echo "Apple's command line tools are missing. Run: xcode-select --install"; exit 1; }
app=${PLUGIN:-$(find /Applications "$HOME/Applications" -maxdepth 4 -name 'C-DSP-8x12-DL.app' 2>/dev/null | head -1)}
prog="$app/Contents/Resources/add/minidsp_dirac"
[ -f "$prog" ] || { echo "The plugin was not found. Say where it is: PLUGIN=/path/C-DSP-8x12-DL.app $0 $mode"; exit 1; }
pgrep -x minidsp_dirac >/dev/null && { echo "minidsp_dirac is already running. Close Dirac Live and the plugin first."; exit 1; }

mkdir -p build
set -e
clang -arch x86_64 -O2 -dynamiclib usbnet.c -o build/usbnet.dylib -framework CoreFoundation -framework IOKit
clang -O2 usbhost.c -o build/usbhost -framework CoreFoundation -framework IOKit
cat "$prog" > build/minidsp_dirac
chmod +x build/minidsp_dirac
codesign --force --sign - build/usbnet.dylib
codesign --force --sign - build/minidsp_dirac
set +e

host=
main=
trap '[ -n "$main" ] && kill "$main" 2>/dev/null; [ -n "$host" ] && kill "$host" 2>/dev/null' EXIT
trap 'exit 130' INT TERM
to=127.0.0.1:5334
case $mode in
  fake) python3 -u fakehost.py > build/host.log 2>&1 & host=$! ;;
  usb) ./build/usbhost > build/host.log 2>&1 & host=$! ;;
  *)
    to=$mode
    ip=${to%:*} port=5334
    [ "$ip" != "$to" ] && port=${to##*:}
    said=
    for _ in $(seq 150); do
      nc -z -w 2 "$ip" "$port" >/dev/null 2>&1 && break
      [ -z "$said" ] && { said=1; echo "Waiting for $ip. In the app: Dirac, Measure with Dirac Live."; }
      sleep 2
    done
    nc -z -w 2 "$ip" "$port" >/dev/null 2>&1 || { echo "Nothing answers at $ip, port $port. Check the network and the address (Setup, This device)."; exit 1; }
    ;;
esac
if [ -n "$host" ]; then
  sleep 1
  kill -0 "$host" 2>/dev/null || { cat build/host.log; host=; exit 1; }
fi
: > build/usb.log
# minidsp_dirac writes in the preset in use and does not change its stamp: the copies the bench keeps are not to be trusted after this
[ -f ../copies.json ] && echo '{}' > ../copies.json
echo "Starting minidsp_dirac. When it says it is connected to the DSP, open Dirac Live. Ctrl+C to stop."
echo "Logs: build/program.log, build/usb.log (commands and sizes only), build/host.log"
shift
show=
[ "${1:-}" = open ] && { show=1; shift; }
: > build/program.log
USBNET=$to USBNET_LOG="$PWD/build/usb.log" DYLD_INSERT_LIBRARIES="$PWD/build/usbnet.dylib" ./build/minidsp_dirac "$@" <&0 > >(tee build/program.log) 2>&1 &
main=$!
if [ -n "$show" ]; then
  for _ in $(seq 40); do
    grep -q "Started upnp" build/program.log && break
    kill -0 "$main" 2>/dev/null || break
    sleep 0.5
  done
  if grep -q "Started upnp" build/program.log; then
    live=${DIRACLIVE:-/Applications/Dirac/Live/DiracLive.app}
    open "$live" || echo "Dirac Live was not found. Open it by hand."
    seen= away=0 cut=0
    while kill -0 "$main" 2>/dev/null; do
      if pgrep -x DiracLive >/dev/null; then seen=1; away=0; elif [ -n "$seen" ]; then away=$((away + 1)); fi
      [ "$away" -ge 3 ] && { echo "Dirac Live was closed."; break; }
      if grep "^usbnet: " build/program.log | tail -1 | grep -q "the link to the DSP closed"; then cut=$((cut + 1)); else cut=0; fi
      [ "$cut" -ge 15 ] && { echo "The app took the DSP back. Close Dirac Live."; break; }
      sleep 1
    done
  fi
  kill "$main" 2>/dev/null
fi
wait "$main"
main=
