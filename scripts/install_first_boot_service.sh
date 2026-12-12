#!/usr/bin/env bash
# install_first_boot_service.sh — bake automatic per-Pi identity into the image.
#
# Run ONCE on the GOLDEN Pi, after the final git pull and before imaging
# the SD card:
#
#   sudo bash scripts/install_first_boot_service.sh
#
# It copies pi_first_boot_unique.sh to /usr/local/lib/robot-first-boot.sh
# (not dependent on the repo/home path) and installs+enables a oneshot
# systemd service that runs it at every boot with
# `--apply --reboot-if-changed`. The script is a no-op once this Pi's
# hostname matches its own CPU-serial-derived ID, so cloned cards
# self-configure on their FIRST boot in the new Pi, reboot once, and then
# boot normally forever with their own hostname/SSH keys/AP SSID.
#
# It does NOT apply anything itself: enable-only. The golden Pi will apply
# its own identity on its next boot (which is correct — clones then detect
# THEIR mismatch and apply theirs). If you manually TEST apply on the
# golden Pi before imaging, delete the test AP profile afterwards so
# clones don't briefly broadcast the golden SSID:
#   sudo nmcli connection delete robot-ap
#
# --dry-run prints the plan and the unit file, changing nothing.
# Re-run after any update to pi_first_boot_unique.sh + re-pull, before
# re-imaging, so the baked copy stays current.

if [[ "${BASH_SOURCE[0]:-}" != "${0:-}" ]]; then
  echo "ERROR: don't source this script; run it: sudo bash ${BASH_SOURCE[0]}" >&2
  return 1 2>/dev/null || exit 1
fi

set -u

DRY=0
case "${1:-}" in
  --dry-run|"") [ -n "${1:-}" ] && DRY=1 || DRY=0 ;;
  *) echo "usage: $0 [--dry-run]" >&2; exit 2 ;;
esac

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$SRC_DIR/pi_first_boot_unique.sh"
DEST="/usr/local/lib/robot-first-boot.sh"
UNIT_PATH="/etc/systemd/system/robot-first-boot.service"

[ -f "$SRC" ] || { echo "ERROR: $SRC not found (run from the repo checkout)" >&2; exit 1; }

unit_text() {
  cat <<'EOF'
[Unit]
Description=Robot first-boot unique identity and local AP
After=local-fs.target network-pre.target NetworkManager.service
Wants=network-pre.target NetworkManager.service
Before=ssh.service sshd.service avahi-daemon.service

[Service]
Type=oneshot
ExecStart=/usr/local/lib/robot-first-boot.sh --apply --reboot-if-changed
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF
}

if [ "$DRY" -eq 1 ]; then
  echo "DRY-RUN: would install:"
  echo "  $SRC -> $DEST (mode 0755)"
  echo "  $UNIT_PATH with contents:"
  unit_text | sed 's/^/    /'
  echo "  systemctl daemon-reload && systemctl enable robot-first-boot.service"
  echo "Nothing changed. Re-run as root without --dry-run to install."
  exit 0
fi

[ "$(id -u)" -eq 0 ] || { echo "ERROR: needs root (sudo bash $0)" >&2; exit 1; }

mkdir -p "$(dirname "$DEST")"
install -m 0755 "$SRC" "$DEST"
unit_text > "$UNIT_PATH"
systemctl daemon-reload
systemctl enable robot-first-boot.service

echo "Installed and enabled robot-first-boot.service."
echo "It runs pi_first_boot_unique.sh --apply --reboot-if-changed at boot;"
echo "once a Pi's hostname matches its own serial ID it is a no-op."
echo "Do not start it manually on the golden image unless testing — and if"
echo "you test-apply, delete the AP profile before imaging:"
echo "  sudo nmcli connection delete robot-ap"
