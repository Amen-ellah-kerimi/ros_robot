#!/usr/bin/env bash
# pi_first_boot_unique.sh — give a cloned Pi its own identity + local AP.
#
# Run ONCE on each Pi after flashing a cloned SD card (golden image),
# before putting it in the workshop:
#
#   sudo bash scripts/pi_first_boot_unique.sh --apply
#
# Without --apply this is a DRY-RUN: it only prints what would change.
#
# What --apply does, derived from THIS Pi's hardware CPU serial
# (/proc/cpuinfo "Serial", last 6 chars = the unique ID):
#   1. hostname        -> robot-<id>          (was: raspberrypi, same on clones)
#   2. machine-id      -> regenerated         (clones otherwise share one)
#   3. SSH host keys   -> regenerated         (clones otherwise share keys;
#                                              "REMOTE HOST IDENTIFICATION HAS CHANGED")
#   4. Wi-Fi hotspot   -> SSID "Robot-<ID>", password $ROBOT_AP_PASSWORD
#                         (default: robot1234), NetworkManager shared AP.
#                         Dashboard then lives at http://10.42.0.1:5000
#                         (and usually http://robot-<id>.local:5000).
#
# Idempotent: if the hostname already matches this Pi's ID, steps 1-3
# are skipped (keys are NOT regenerated on every run). Step 4 only
# (re)creates the hotspot profile if its SSID is not already this Pi's.
#
# First-boot mode (robot-first-boot.service, installed on the golden image
# by scripts/install_first_boot_service.sh):
#   --apply --reboot-if-changed
# applies only while hostname != this Pi's derived hostname, then reboots
# once so the new hostname/machine-id/AP take effect cleanly. Later boots
# are a quick no-op.
#
# Notes:
# - AP mode owns wlan0: while the hotspot is up, wlan0 cannot also be a
#   Wi-Fi client. Do `git pull`/updates over ethernet, or delete the
#   profile first:  nmcli connection delete robot-ap
# - All workshop Pis may share the same AP password; the SSID (and
#   hostname) is what tells them apart.
# Refuse to be sourced: `exit` below would close the caller's shell and
# `set -u` would leak into it. Always run it in its own shell.
if [[ "${BASH_SOURCE[0]:-}" != "${0:-}" ]]; then
  echo "ERROR: don't source this script; run it: sudo bash ${BASH_SOURCE[0]} --apply" >&2
  return 1 2>/dev/null || exit 1
fi

set -u

APPLY=0
REBOOT_IF_CHANGED=0
CHANGED=0
for arg in "$@"; do
  case "$arg" in
    --apply) APPLY=1 ;;
    --dry-run) APPLY=0 ;;
    --reboot-if-changed) REBOOT_IF_CHANGED=1 ;;
    *) echo "usage: $0 [--dry-run|--apply] [--reboot-if-changed]" >&2; exit 2 ;;
  esac
done

# --- unique ID from STABLE hardware identifiers only -----------------------
# CRITICAL: never derive the ID from /etc/machine-id. This script regenerates
# machine-id when applying, so a machine-id-derived ID changes every boot
# and the hostname would mismatch forever (reboot loop on images whose
# /proc/cpuinfo has no Serial line, e.g. Ubuntu Server ARM). Sources, in
# order: cpuinfo Serial -> device-tree serial-number -> wlan0/eth0 MAC.
SERIAL="$(awk '/^Serial/{print $3; exit}' /proc/cpuinfo 2>/dev/null || true)"
if [ -z "$SERIAL" ] && [ -r /proc/device-tree/serial-number ]; then
  SERIAL="$(tr -d '\0[:space:]' < /proc/device-tree/serial-number 2>/dev/null || true)"
fi
ID=""
if [ -n "$SERIAL" ] && [ "${#SERIAL}" -ge 6 ]; then
  ID="$(printf '%s' "$SERIAL" | tail -c 6 | tr '[:upper:]' '[:lower:]')"
fi
if ! printf '%s' "$ID" | grep -qE '^[0-9a-f]{6}$'; then
  for iface in wlan0 eth0; do
    MAC="$(cat "/sys/class/net/$iface/address" 2>/dev/null || true)"
    MAC="${MAC//:/}"
    if printf '%s' "$MAC" | grep -qE '^[0-9a-fA-F]{12}$'; then
      ID="$(printf '%s' "$MAC" | tail -c 6 | tr '[:upper:]' '[:lower:]')"
      break
    fi
  done
fi
printf '%s' "$ID" | grep -qE '^[0-9a-f]{6}$' || {
  echo "ERROR: no stable hardware ID found (cpuinfo/device-tree/MAC); refusing to apply" >&2
  exit 1
}

NEW_HOSTNAME="robot-$ID"
SSID="Robot-${ID^^}"
AP_PASSWORD="${ROBOT_AP_PASSWORD:-robot1234}"
CUR_HOSTNAME="$(hostname)"

echo "Pi identity:  id=$ID  hostname=$CUR_HOSTNAME -> $NEW_HOSTNAME"
echo "Local AP:     SSID=$SSID  password=$AP_PASSWORD  dashboard=http://10.42.0.1:5000"

if [ "$APPLY" -ne 1 ]; then
  echo "DRY-RUN: nothing changed. Re-run as root to apply:"
  echo "  sudo bash ${BASH_SOURCE[0]} --apply"
  if [ "$REBOOT_IF_CHANGED" -eq 1 ]; then
    echo "  (with --reboot-if-changed: would also reboot once after applying)"
  fi
  exit 0
fi

[ "$(id -u)" -eq 0 ] || { echo "ERROR: --apply needs root (sudo)" >&2; exit 1; }

# --- 1-3. hostname / machine-id / SSH keys (only if identity changes) -----
if [ "$CUR_HOSTNAME" != "$NEW_HOSTNAME" ]; then
  CHANGED=1
  echo "Setting unique identity for this Pi..."
  if command -v hostnamectl >/dev/null 2>&1; then
    hostnamectl set-hostname "$NEW_HOSTNAME" || true
  fi
  if [ "$(hostname)" != "$NEW_HOSTNAME" ]; then
    printf '%s\n' "$NEW_HOSTNAME" > /etc/hostname
    sed -i "s/^127\\.0\\.1\\.1.*/127.0.1.1\t$NEW_HOSTNAME/" /etc/hosts 2>/dev/null || true
    hostname "$NEW_HOSTNAME" || true
  fi

  rm -f /etc/machine-id /var/lib/dbus/machine-id
  if command -v systemd-machine-id-setup >/dev/null 2>&1; then
    systemd-machine-id-setup >/dev/null 2>&1 || true
  fi
  mkdir -p /var/lib/dbus
  ln -sf /etc/machine-id /var/lib/dbus/machine-id

  rm -f /etc/ssh/ssh_host_*_key /etc/ssh/ssh_host_*_key.pub
  if command -v dpkg-reconfigure >/dev/null 2>&1; then
    dpkg-reconfigure -f noninteractive openssh-server >/dev/null 2>&1 || ssh-keygen -A
  else
    ssh-keygen -A
  fi
  systemctl restart ssh >/dev/null 2>&1 || systemctl restart sshd >/dev/null 2>&1 || true
else
  echo "Hostname already $NEW_HOSTNAME — keeping machine-id and SSH keys."
fi

# --- 4. local AP (NetworkManager hotspot on wlan0) -------------------------
if command -v nmcli >/dev/null 2>&1 && ip link show wlan0 >/dev/null 2>&1; then
  EXISTING_SSID="$(nmcli -g 802-11-wireless.ssid connection show robot-ap 2>/dev/null || true)"
  if [ "$EXISTING_SSID" = "$SSID" ]; then
    echo "Hotspot profile 'robot-ap' already has SSID=$SSID — bringing it up."
    nmcli connection up robot-ap >/dev/null 2>&1 || true
  else
    echo "Creating hotspot profile 'robot-ap' (SSID=$SSID)..."
    nmcli connection delete robot-ap >/dev/null 2>&1 || true
    # Creates a shared (NAT) AP; NetworkManager serves 10.42.0.1/24.
    nmcli device wifi hotspot ifname wlan0 con-name robot-ap \
        ssid "$SSID" password "$AP_PASSWORD" || \
      echo "WARN: hotspot creation failed (wlan0 busy as a client? stop it first: nmcli device disconnect wlan0)"
  fi
else
  echo "WARN: nmcli/wlan0 not available — skipping AP setup (ethernet/LAN only)."
fi

if [ "$REBOOT_IF_CHANGED" -eq 1 ] && [ "$CHANGED" -eq 1 ] && [ "$(hostname)" = "$NEW_HOSTNAME" ]; then
  echo "Identity changed — rebooting so hostname/machine-id/AP apply cleanly..."
  sleep 2
  systemctl reboot || reboot || true
fi

echo "Done. Reboot recommended:  sudo reboot"
echo "After reboot: join Wi-Fi \"$SSID\", open http://10.42.0.1:5000"
