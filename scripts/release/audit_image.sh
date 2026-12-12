#!/usr/bin/env bash
# Read-only audit before producing a distributable Raspberry Pi SD-card image.
set -u
echo "=== Robot SD-card privacy / identity audit (read-only) ==="
echo "Reports paths and status only; it never prints credential contents."
echo
for home_dir in /home/*; do
  [[ -d "$home_dir" ]] || continue
  user_name="$(basename "$home_dir")"
  echo "User: $user_name"
  if [[ -d "$home_dir/.ssh" ]]; then
    echo "  [REVIEW] .ssh directory exists:"
    find "$home_dir/.ssh" -maxdepth 1 -type f -printf '    %f\n' 2>/dev/null
  else echo "  [ OK ] no .ssh directory"; fi
  for item in .git-credentials .config/gh/hosts.yml .bash_history .python_history; do
    [[ ! -e "$home_dir/$item" ]] || echo "  [REVIEW] $item exists"
  done
  [[ ! -f "$home_dir/.gitconfig" ]] || echo "  [REVIEW] global Git config exists (inspect name/email and credential helpers locally)"
done
echo
if compgen -G '/etc/ssh/ssh_host_*_key' >/dev/null; then echo "[REVIEW] SSH server host keys exist; cloned cards need unique host keys."; else echo "[ OK ] no SSH server host private keys found"; fi
[[ ! -f /etc/machine-id ]] || echo "[REVIEW] /etc/machine-id exists; cloned machines need unique machine IDs."
[[ ! -f /etc/hostname ]] || { printf '[INFO] hostname: '; cat /etc/hostname; }
[[ ! -d /var/lib/cloud ]] || echo "[REVIEW] cloud-init state exists; verify clone/first-boot behavior."
echo
echo "Also inspect Netplan/NetworkManager Wi-Fi profiles, Git remotes/config,"
echo "cached tokens, shell histories, browser data, logs, and personal files."
echo "No cleanup was performed. Follow docs/04-sd-card-release.md before cloning."
