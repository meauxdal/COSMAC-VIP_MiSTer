#!/bin/bash
# COSMAC VIP serial bridge: exposes the core's serial port (/dev/ttyS1,
# 9600 8N1) on TCP port 2323, so a terminal on another computer can talk to
# the J-VIP serial monitor. Copy to /media/fat/Scripts/ and run it from the
# Scripts menu; run it again to stop. Connect with a raw TCP client (PuTTY
# "Raw", or nc/ncat), not telnet, which sends negotiation bytes.
set -eu

DEVICE=/dev/ttyS1
PORT=2323
STATE=/run/vip-serial
LOG=/tmp/vip-serial.log

if [ "${1:-}" = --bridge ]; then
    socat_pid=
    cleanup() {
        trap - EXIT INT TERM
        [ -n "$socat_pid" ] && kill "$socat_pid" 2>/dev/null || true
        rm -f "$STATE/pid"
    }
    trap cleanup EXIT
    trap 'exit 0' INT TERM
    echo "$$" > "$STATE/pid"
    stty -F "$DEVICE" 9600 raw -echo -ixon -ixoff -crtscts \
        cs8 -parenb -cstopb clocal
    # One client at a time; listen again after each disconnect.
    while true; do
        socat -d TCP-LISTEN:"$PORT",reuseaddr FILE:"$DEVICE",raw,echo=0 \
            9>&- &
        socat_pid=$!
        wait "$socat_pid" || sleep 1
        socat_pid=
    done
fi

pause() {
    [ -t 0 ] || return 0
    printf '\nPress Enter to return to the MiSTer menu.'
    IFS= read -r _ || true
}
trap pause EXIT

for command in flock nohup readlink stty socat; do
    command -v "$command" >/dev/null || {
        echo "Required command missing: $command"
        exit 1
    }
done
[ -c "$DEVICE" ] || { echo "UART not found: $DEVICE"; exit 1; }
mkdir -p "$STATE"
exec 9>"$STATE/lock"
if ! flock -n 9; then
    if [ -r "$STATE/pid" ]; then
        read -r pid < "$STATE/pid"
        case "$pid" in
            ''|*[!0-9]*) echo 'Invalid bridge PID.'; exit 1 ;;
        esac
        kill -TERM "$pid"
        echo 'VIP serial bridge: OFF.'
    else
        echo 'VIP serial bridge is starting or stopping. Try again shortly.'
    fi
    exit 0
fi

rm -f "$STATE/pid"
nohup /bin/bash "$(readlink -f "$0")" --bridge </dev/null >"$LOG" 2>&1 &
ip=$(hostname -I 2>/dev/null | cut -d' ' -f1)
echo "VIP serial bridge: ON at ${ip:-this MiSTer}, TCP port $PORT."
echo 'In the core: System > Serial = On, UART connection = None,'
echo 'Boot key = D (J-VIP Serial) with the J-VIP ROM loaded.'
echo 'Connect a raw TCP terminal, 9600 8N1 is set here.'
echo 'Run this script again to stop the bridge.'
echo "Status and errors: $LOG"
