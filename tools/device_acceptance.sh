#!/usr/bin/env bash
# Runs only on the dedicated Android emulator passed by CI.
set -euo pipefail

serial=${1:?Pass the disposable emulator serial}
if [[ ! "$serial" =~ ^emulator-[0-9]+$ ]] || [[ "$(adb -s "$serial" shell getprop ro.kernel.qemu | tr -d '\r')" != 1 ]]; then
  echo "Device acceptance requires an emulator" >&2
  exit 2
fi
mode=${2:-full}
report=build/device-acceptance
case "$mode" in
  full) ;;
  native-16k) report="$report/native-16k" ;;
  *) echo "Unknown acceptance mode: $mode" >&2; exit 2 ;;
esac
mkdir -p "$report"
page_size=$(adb -s "$serial" shell getconf PAGE_SIZE | tr -d '\r')
sdk=$(adb -s "$serial" shell getprop ro.build.version.sdk | tr -d '\r')
printf 'page_size=%s\nsdk=%s\n' "$page_size" "$sdk" > "$report/memory-pages.txt"
if [[ "$mode" == native-16k && "$page_size" != 16384 ]]; then
  echo "The native acceptance device reported $page_size bytes per page" >&2
  exit 1
fi
sha256sum app/build/outputs/apk/debug/app-debug.apk > "$report/apk.sha256"
adb -s "$serial" shell getprop ro.build.fingerprint > "$report/system.txt"
adb -s "$serial" shell getprop ro.product.cpu.abilist >> "$report/system.txt"
adb -s "$serial" shell wm size >> "$report/system.txt"
adb -s "$serial" shell wm density >> "$report/system.txt"
cat "$report/system.txt"
adb -s "$serial" install -r app/build/outputs/apk/debug/app-debug.apk
adb -s "$serial" install -r app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb -s "$serial" shell cat /proc/meminfo > "$report/guest-memory-before-tests.txt"

run_tests() {
  local name=$1
  local started_at=$SECONDS
  local verdict=0
  shift
  adb -s "$serial" shell am instrument -w -r "$@" \
    dev.clickn.translate.debug.test/androidx.test.runner.AndroidJUnitRunner > "$report/$name.log" || verdict=$?
  printf '\nQA_WALL_SECONDS=%d\n' "$((SECONDS - started_at))" >> "$report/$name.log"
  python3 - "$name" "$report" <<'PY' || verdict=$?
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, "tools")
from collect_validation import instrumentation

name, directory = sys.argv[1], Path(sys.argv[2])
log = directory / (name + ".log")
try:
    result = instrumentation(log)
except ValueError:
    print(log.read_text(errors="replace")[-12000:], file=sys.stderr)
    raise
(directory / (name + ".json")).write_text(json.dumps(result, indent=2) + "\n")
print(f"{name}: {result['passed']} passed, {result['skipped']} skipped")
if os.environ.get("GITHUB_STEP_SUMMARY"):
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
        print(f"- {name}: {result['passed']} passed, {result['skipped']} skipped.", file=summary)
if result["passed"] == 0 or (name != "device-suite" and result["skipped"]):
    raise SystemExit(f"No complete result for {name}")
PY
  if (( verdict != 0 )); then
    # An instrumentation process can exit before reporting its first test.
    adb -s "$serial" logcat -d -b crash -t 300 > "$report/$name-android-crash.txt" || true
    adb -s "$serial" shell dumpsys activity exit-info dev.clickn.translate.debug > "$report/$name-android-exit.txt" || true
    adb -s "$serial" shell cat /proc/meminfo > "$report/$name-android-memory.txt" || true
    adb -s "$serial" logcat -d -b system -b main -t 2400 ActivityManager:I AndroidRuntime:E DEBUG:F libc:F '*:S' \
      > "$report/$name-android-lifecycle.txt" || true
  fi
  return "$verdict"
}

run_native_ocr() {
  local ocr paddle_checks device_files file
  run_tests arabic-ocr -e class dev.clickn.translate.ocr.TesseractArabicOcrIntegrationTest -e downloadModels true -e stageOwnedProbe true || failure=1
  run_tests native-page -e class dev.clickn.translate.ocr.TesseractOwnedScreenProbeTest -e tessProbe true || failure=1
  ocr=dev.clickn.translate.ocr
  paddle_checks="$ocr.PaddleArabicParagraphIntegrationTest,$ocr.DBPostprocessorIntegrationTest"
  paddle_checks+=",$ocr.ArabicMarksIntegrationTest#aSecondDetachedMarkBelowAFathaPreventsShaddaRemoval"
  run_tests paddle-arabic -e class "$paddle_checks" -e paddleArabic true -e downloadModels true || failure=1
  device_files=/sdcard/Android/data/dev.clickn.translate.debug/files
  for file in "qa/arabic-english-ocr-result-api${sdk}.json" tess-probe-result/result.json paddle-arabic-qa/result.json; do
    adb -s "$serial" pull "$device_files/$file" "$report/${file%/*}-blocks.json" || echo "OCR diagnostic unavailable: $file" >&2
  done
}

stage_upgrade_fixture() {
  local package=$1 source=$2 staged expected actual
  # Windows adb shell may treat byte 0x1a in redirected stdin as EOF. Transfer
  # binary data through adb sync, then stream it to the private directory on-device.
  staged=$(adb -s "$serial" shell mktemp /data/local/tmp/cnt-upgrade.XXXXXX | tr -d '\r') || return 1
  [[ "$staged" =~ ^/data/local/tmp/cnt-upgrade\.[a-zA-Z0-9]{6}$ ]] || return 1
  if ! adb -s "$serial" push "$source" "$staged" ||
     ! adb -s "$serial" shell "cat '$staged' | run-as $package sh -c 'cat > files/qa-apk-upgrade/newer.apk'"; then
    adb -s "$serial" shell rm -f "$staged"
    return 1
  fi
  adb -s "$serial" shell rm -f "$staged" || return 1
  expected=$(sha256sum "$source" | cut -d' ' -f1) || return 1
  actual=$(adb -s "$serial" shell run-as "$package" sha256sum files/qa-apk-upgrade/newer.apk | cut -d' ' -f1) || return 1
  [[ "$expected" == "$actual" ]] || { echo "Upgrade APK changed during staging" >&2; return 1; }
}

run_apk_upgrade() {
  local package=dev.clickn.translate.debug
  local test_class=dev.clickn.translate.update.ApkInstallerContinuityIntegrationTest
  local current=app/build/outputs/apk/debug/app-debug.apk fixtures=build/qa-apk-upgrade
  python3 tools/prepare_update_apks.py "$current" "$fixtures" || return 1
  adb -s "$serial" shell run-as "$package" mkdir -p files/qa-apk-upgrade || return 1
  stage_upgrade_fixture "$package" "$fixtures/newer.apk" || return 1
  adb -s "$serial" shell cmd appops set "$package" REQUEST_INSTALL_PACKAGES allow || return 1
  run_tests apk-installer-handoff -e class "$test_class#sameSignedApkOpensAndroidInstallerAndCorruptCopyCannotStartIt" -e apkUpgradePhase inspect || return 1
  adb -s "$serial" exec-out run-as "$package" cat files/qa-apk-upgrade/installer.png > "$report/apk-installer.png" || return 1
  # Stage a lower, same-signed app in place, then install the untouched current APK as a normal upgrade.
  adb -s "$serial" install -r -d "$fixtures/older.apk" || return 1
  adb -s "$serial" shell dumpsys package "$package" > "$fixtures/prior-package.txt" || return 1
  grep -m 1 -E 'versionCode=[0-9]+' "$fixtures/prior-package.txt" > "$report/apk-prior-version.txt" || return 1
  grep -Eq "versionCode=$(cat "$fixtures/older-code.txt")([^0-9]|$)" "$report/apk-prior-version.txt" || return 1
  adb -s "$serial" install -r "$current" || return 1
  run_tests apk-in-place-update -e class "$test_class#anInPlaceUpgradePreservesSettingsAndQueuedModelAndLaunchesTheRealApplication" -e apkUpgradePhase recover
}

# Retain independent results even if one scenario fails.
failure=0
if [[ "$mode" == native-16k ]]; then
  run_tests onnx-identity -e class dev.clickn.translate.ocr.OnnxRuntimeIdentityIntegrationTest || failure=1
  run_tests capture-region-pixels -e class dev.clickn.translate.capture.LoopRoiSamplingIntegrationTest || failure=1
  run_native_ocr
  exit "$failure"
fi
# The compact RTL fixture requires 300–340 dp. Real AVD profiles frequently
# default to 411 dp or wider. Preserve any caller overrides, even on failure.
initial_size=$(adb -s "$serial" shell wm size | tr -d '\r' | sed -n 's/^Override size: //p')
initial_density=$(adb -s "$serial" shell wm density | tr -d '\r' | sed -n 's/^Override density: //p')
restore_display() {
  adb -s "$serial" shell wm size "${initial_size:-reset}"
  adb -s "$serial" shell wm density "${initial_density:-reset}"
}
trap restore_display EXIT
adb -s "$serial" shell wm size 720x1280
adb -s "$serial" shell wm density 360
adb -s "$serial" shell wm size >> "$report/system.txt"
adb -s "$serial" shell wm density >> "$report/system.txt"
python3 tools/mobile_onboarding_smoke.py --serial "$serial" --output "$report/onboarding" || failure=1
run_tests update-dialog -e class dev.clickn.translate.ui.UpdateDialogSurfaceIntegrationTest -e updateSurface true || failure=1
if adb -s "$serial" shell run-as dev.clickn.translate.debug test -f files/qa-update-320dp-large-rtl.png; then
  adb -s "$serial" exec-out run-as dev.clickn.translate.debug cat files/qa-update-320dp-large-rtl.png > "$report/update-320dp-large-rtl.png"
fi
provider_files=(portrait.png landscape.png landscape-ime.png libre-failure.png libre-failure.txt landscape-failure.png landscape-failure.txt)
provider_dir=files/qa-provider-rotation
# install -r reuses private test files. The report should contain images from this run only.
provider_paths=()
for item in "${provider_files[@]}"; do provider_paths+=("$provider_dir/$item"); done
adb -s "$serial" shell run-as dev.clickn.translate.debug rm -f "${provider_paths[@]}" ||
  { echo "Could not clear previous provider test files" >&2; failure=1; }
run_tests provider-rotation -e class dev.clickn.translate.ui.ProviderEditorRotationIntegrationTest -e providerRotation true || failure=1
for item in "${provider_files[@]}"; do
  if adb -s "$serial" shell run-as dev.clickn.translate.debug test -f "$provider_dir/$item"; then
    adb -s "$serial" exec-out run-as dev.clickn.translate.debug cat "$provider_dir/$item" > "$report/provider-$item" ||
      { echo "Could not collect provider-$item" >&2; failure=1; }
  else
    rm -f -- "$report/provider-$item"
  fi
done
run_tests home-overlay-denial -e class dev.clickn.translate.ui.HomeOverlayPermissionIntegrationTest -e homeOverlayDenial true || failure=1
run_tests offline-download-recovery -e class dev.clickn.translate.ui.OfflineDownloadRecoveryIntegrationTest -e offlineRecovery true || failure=1
if adb -s "$serial" shell run-as dev.clickn.translate.debug test -f files/qa-offline-queued-pair.png; then
  adb -s "$serial" exec-out run-as dev.clickn.translate.debug cat files/qa-offline-queued-pair.png > "$report/offline-queued-pair.png"
fi
cold_queue=dev.clickn.translate.update.ColdDownloadQueueIntegrationTest
run_tests cold-queue-stage -e class "$cold_queue#stagePersistentWorkAndCloseSettings" -e coldQueuePhase stage || failure=1
adb -s "$serial" shell am force-stop dev.clickn.translate.debug
run_tests cold-queue-recover -e class "$cold_queue#sameQueueSurvivesProcessDeathAndCancellingAnApkKeepsBothModels" -e coldQueuePhase recover || failure=1
run_tests shared-preview -e class dev.clickn.translate.ui.SharedPhotoPreviewIntegrationTest -e sharedPreview true || failure=1
for frame in shared-preview-landscape gallery-review-recreated gallery-preparing-recreated gallery-import-cancelled; do
  if adb -s "$serial" shell run-as dev.clickn.translate.debug test -f "files/qa-$frame.png"; then
    adb -s "$serial" exec-out run-as dev.clickn.translate.debug cat "files/qa-$frame.png" > "$report/$frame.png"
  fi
done
# These tests exercise the enabled features, including Android's contextual action toolbar.
# The fresh-install journey above runs with the normal initial permissions.
adb -s "$serial" shell cmd appops set dev.clickn.translate.debug SYSTEM_ALERT_WINDOW allow
adb -s "$serial" shell cmd appops set dev.clickn.translate.debug GET_USAGE_STATS allow
adb -s "$serial" shell pm grant dev.clickn.translate.debug android.permission.POST_NOTIFICATIONS
floating_visibility='dev.clickn.translate.capture.MediaProjectionConsentIntegrationTest#floatingButtonStaysUntilTheUserOptsInAndReturnsFromItsNotification'
adb -s "$serial" shell run-as dev.clickn.translate.debug rm -f files/qa-floating-default.png files/qa-floating-hidden.png files/qa-floating-restored.png
run_tests floating-default -e class "$floating_visibility" -e floatingVisibility default || failure=1
adb -s "$serial" shell am force-stop dev.clickn.translate.debug
run_tests floating-restart -e class "$floating_visibility" -e floatingVisibility restart || failure=1
for frame in default hidden restored; do
  adb -s "$serial" exec-out run-as dev.clickn.translate.debug cat "files/qa-floating-$frame.png" > "$report/floating-$frame.png" || failure=1
done
run_tests device-suite || failure=1
mkdir -p "$report/settings-preview"
for frame in SOLID DASHED DOTTED DOUBLE GROOVE; do
  adb -s "$serial" exec-out run-as dev.clickn.translate.debug cat "files/qa-settings-preview/$frame.png" > "$report/settings-preview/$frame.png" || failure=1
done
# Preserve compact-screen layouts and failure states from the actual device suite.
for journey in voice-manager glossary-add translation-memory; do
  source="files/qa-$journey/candidate/light-en"
  output="$report/compact-$journey"
  mkdir -p "$output"
  if adb -s "$serial" shell run-as dev.clickn.translate.debug test -d "$source"; then
    while IFS= read -r name; do
      [[ "$name" =~ ^[a-z0-9-]+\.(png|json)$ ]] || continue
      adb -s "$serial" exec-out run-as dev.clickn.translate.debug cat "$source/$name" > "$output/$name" || failure=1
    done < <(adb -s "$serial" shell run-as dev.clickn.translate.debug ls "$source" | tr -d '\r')
  fi
done
for frame in qa-home-preset-170.png qa-home-gallery-result-rotated.png qa-glossary-app-picker.png; do
  if adb -s "$serial" shell run-as dev.clickn.translate.debug test -s "files/$frame"; then
    adb -s "$serial" exec-out run-as dev.clickn.translate.debug cat "files/$frame" > "$report/$frame" || failure=1
  else
    echo "Missing device screenshot $frame" >&2
    failure=1
  fi
done
mkdir -p "$report/overlay-samples"
for frame in qa-manga-delayed-horizontal.png qa-manga-delayed-vertical.png qa-overlay-vertical-graphemes.png qa-overlay-emoji-edge.png; do
  if adb -s "$serial" shell run-as dev.clickn.translate.debug test -s "files/$frame"; then
    adb -s "$serial" exec-out run-as dev.clickn.translate.debug cat "files/$frame" > "$report/overlay-samples/$frame" || failure=1
  else
    echo "Missing rendered overlay $frame" >&2
    failure=1
  fi
done
# The full suite exercises the compact default display. Record both themes at
# the dimensions used for the reference journey on a second, regular-size viewport.
adb -s "$serial" shell wm size 720x1440
adb -s "$serial" shell wm density 240
for variant in light-en dark-ru; do
  theme=$(echo "$variant" | cut -d- -f1)
  lang=$(echo "$variant" | cut -d- -f2)
  run_tests "voice-$variant" -e class dev.clickn.translate.ui.MiniMaxVoiceJourneyTest \
    -e journeyRun regular -e journeyTheme "$theme" -e journeyLocale "$lang" || failure=1
  output="$report/voice-$variant"
  source="files/qa-voice-manager/regular/$variant"
  mkdir -p "$output"
  for state in 01-field 02-catalog 03-no-results 03-search-match 04-delete 05-use 06-clone 07-design 07-prompt 08-create 09-designed; do
    for ext in png json; do
      name="$state.$ext"
      if adb -s "$serial" shell run-as dev.clickn.translate.debug test -s "$source/$name"; then
        adb -s "$serial" exec-out run-as dev.clickn.translate.debug cat "$source/$name" > "$output/$name" || failure=1
      else
        echo "Missing voice journey frame $variant/$name" >&2
        failure=1
      fi
    done
  done
  for name in $(adb -s "$serial" shell run-as dev.clickn.translate.debug ls "$source" | tr -d '\r' | grep '^failure-after-' || true); do
    adb -s "$serial" exec-out run-as dev.clickn.translate.debug cat "$source/$name" > "$output/$name"
  done
done
# Re-open the editor once more. A returning IME used to move the preview
# button out of view only on some focus/animation schedules.
run_tests voice-trial-reopen -e class 'dev.clickn.translate.ui.MiniMaxVoiceJourneyTest#cloneOptionsAndDesignedVoiceConfirmation' \
  -e journeyRun repeat -e journeyTheme light -e journeyLocale en || failure=1
restore_display
trap - EXIT
adb -s "$serial" shell cmd appops set dev.clickn.translate.debug SYSTEM_ALERT_WINDOW default
adb -s "$serial" shell cmd appops set dev.clickn.translate.debug GET_USAGE_STATS default
if ! run_tests screen-consent -e class 'dev.clickn.translate.capture.MediaProjectionConsentIntegrationTest#denyThenGrantSystemRevokeAndRestart' -e projectionConsent true; then
  failure=1
  for file in activities windows logcat failure; do
    adb -s "$serial" exec-out run-as dev.clickn.translate.debug cat "files/qa-projection-failure/$file.txt" > "$report/consent-$file.txt" || true
  done
fi
adb -s "$serial" logcat -d -s ProjectionConsentTest:I > "$report/consent-timing.log"
if [[ -f "$report/screen-consent.json" ]]; then
  adb -s "$serial" exec-out run-as dev.clickn.translate.debug cat files/qa-projection-restart.png > "$report/projection-restart.png"
fi
run_native_ocr
run_apk_upgrade || failure=1
adb -s "$serial" shell cmd appops set dev.clickn.translate.debug REQUEST_INSTALL_PACKAGES default
exit "$failure"
