# Raspberry Pi SD-card release and cloning

## Release model

Treat the first fully tested card as a **golden image**, not a card containing
a developer account. It contains the OS, ROS 2, project runtime, dependencies,
and generic configuration. Every copied card must receive its own machine
identity and local network credentials.

Do not create a release image until integration and hardware safety acceptance
tests have passed.

## Never distribute

- Personal SSH private keys (such as `id_ed25519`, `id_rsa`, or custom keys).
- Personal `authorized_keys` entries unless intentionally managed for the
  instructor.
- Development SSH `known_hosts` entries.
- Git credentials, GitHub CLI tokens, credential-helper stores, personal
  global Git identity.
- Home/lab Wi-Fi credentials.
- Personal shell histories, temporary files, browser profiles, and unrelated
  documents.
- Local build logs, personal source paths, and development-only environment.

Never copy a private key into project source, docs, an image, or Git.

## Clone identity matters

A full Linux SD-card clone can duplicate `/etc/machine-id`, SSH server host
keys in `/etc/ssh/ssh_host_*`, hostname, cloud-init state, and saved Wi-Fi
profiles. Each robot needs a unique hostname, machine ID, and SSH server host
keys.

## Recommended release workflow

1. Create a dedicated non-personal robot account and document the access policy.
2. Deploy the project under a neutral path such as `/opt/robot_ws`, not a
   developer's home directory.
3. Keep Wi-Fi credentials out of the golden image; configure per robot.
4. Build/test the robot profile on the actual Pi architecture.
5. Run `./scripts/release/audit_image.sh` and resolve all review items.
6. Remove personal development credentials/data only after replacement access
   has been tested.
7. Prepare a tested per-clone first-boot procedure for hostname, machine ID,
   and SSH host-key regeneration.
8. Flash a second SD card and verify it independently.
9. Verify clean boot, network onboarding, robot launch, and access policy.

## Audit

```bash
cd /path/to/robot_ws
./scripts/release/audit_image.sh
```

The audit is read-only. It does not delete keys, histories, Wi-Fi profiles, or
identity files. Cleanup must be deliberate and performed after the replacement
access method has been tested.

## SSH key distinctions

- A private client key in `~/.ssh/` authenticates the developer to remote
  systems; it must not be distributed.
- `authorized_keys` controls who can log in to the Pi; replace personal
  entries with the instructor's intended policy.
- SSH host keys identify the Pi to clients. Each clone needs unique host keys.
- Deleting your client key does not regenerate server host keys.
- Do not casually remove SSH server host keys from a running robot; regenerate
  them through a tested per-clone first-boot procedure.

## Release checklist

- [ ] No personal private SSH keys or tokens.
- [ ] SSH login policy intentional and documented.
- [ ] Unique hostname, machine ID, and SSH host keys per clone.
- [ ] No personal Wi-Fi credentials or fixed lab IP addresses.
- [ ] No personal Git credentials or global Git identity.
- [ ] Project runs without access to the developer's home directory.
- [ ] Second SD-card clone verified from clean boot.
- [ ] Student guide matches the released image.
