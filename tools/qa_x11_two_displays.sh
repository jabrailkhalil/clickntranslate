#!/usr/bin/env bash
# A private X server with two independent RandR outputs. Multiple Xvfb
# screens have separate roots and cannot exercise a drag between screens.
set -euo pipefail
[[ "$GITHUB_ACTIONS" = true && "$CNT_RUNNER_ENVIRONMENT" = github-hosted ]] || exit 2
out="$PWD/build/ui-monitors"
mkdir -p "$out"
tmp=$(mktemp -d "$RUNNER_TEMP/cnt-displays.XXXXXXXX")
cfg="$(basename "$tmp").conf"
cleanup() {
    if [[ -n ${server_pid:-} ]]; then
        kill "$server_pid" 2>/dev/null || true
        wait "$server_pid" 2>/dev/null || true
    fi
    if [[ -f "$tmp/xorg/Xorg.97.log" ]]; then cp "$tmp/xorg/Xorg.97.log" "$out/server.log"; fi
    sudo rm -f -- "/etc/X11/$cfg"
}
trap cleanup EXIT
cat > "$tmp/$cfg" <<'EOF'
Section "ServerFlags"
    Option "AutoAddDevices" "off"
    Option "AutoAddGPU" "off"
    Option "AllowMouseOpenFail" "true"
EndSection
Section "Device"
    Identifier "virtual-gpu"
    Driver "dummy"
    VideoRam 163840
EndSection
Section "Monitor"
    Identifier "virtual-panel"
    HorizSync 5-200
    VertRefresh 5-200
EndSection
Section "Screen"
    Identifier "virtual-desktop"
    Device "virtual-gpu"
    Monitor "virtual-panel"
    DefaultDepth 24
    SubSection "Display"
        Depth 24
        Virtual 3840 1200
        Modes "1920x1080" "1280x960"
    EndSubSection
EndSection
EOF
# The unprivileged server accepts only a config relative to its search path.
sudo install -m 0644 "$tmp/$cfg" "/etc/X11/$cfg"
export DISPLAY=:97 XAUTHORITY="$tmp/authority" XDG_RUNTIME_DIR="$tmp" XDG_DATA_HOME="$tmp"
touch "$XAUTHORITY"
xauth add "$DISPLAY" . "$(mcookie)"
/usr/lib/xorg/Xorg "$DISPLAY" -config "$cfg" -auth "$XAUTHORITY" -nolisten tcp \
    -noreset -novtswitch -sharevts >"$out/console.log" 2>&1 &
server_pid=$!
for i in {1..100}; do
    if xrandr --query > "$out/initial.txt" 2>/dev/null; then break; fi
    if ! kill -0 "$server_pid" 2>/dev/null; then cat "$out/console.log"; exit 1; fi
    sleep .1
done
xrandr --addmode DUMMY1 1280x960
xrandr --output DUMMY0 --primary --mode 1920x1080 --pos 1280x0 \
       --output DUMMY1 --mode 1280x960 --pos 0x120
xrandr --listmonitors | tee "$out/layout.txt"
grep -q '^Monitors: 2' "$out/layout.txt"
CNT_QA_NEEDS_SECOND_DISPLAY=1 python tools/run_regression_tests.py --qt-platform xcb \
    --output "$out/checks" --basetemp "$out/tmp" tests/test_startup_monitors.py \
    tests/test_owned_window_monitors.py \
    tests/test_popup_monitor_coordinates.py::test_real_native_menu_follows_window_on_each_connected_screen \
    tests/test_control_hover_hints.py::test_native_hover_help_is_visible_inside_each_monitor_and_can_be_disabled
# Swap the monitors before unplugging the right-hand one. It now lies
# completely outside the remaining display and stale coordinates are obvious.
xrandr --output DUMMY0 --primary --mode 1920x1080 --pos 0x0 \
       --output DUMMY1 --mode 1280x960 --pos 1920x120
xrandr --listmonitors | tee "$out/swapped.txt"
CNT_QA_XORG_PID="$server_pid" python tools/run_regression_tests.py --qt-platform xcb \
    --output "$out/hotplug" --basetemp "$out/plug-tmp" tools/qa_x11_hotplug.py
