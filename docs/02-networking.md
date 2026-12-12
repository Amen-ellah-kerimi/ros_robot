# Robot and station networking

## Goal

Students connect a Raspberry Pi robot and PC without editing CycloneDDS XML,
hard-coding IP addresses, or configuring DHCP reservations. The normal
workshop topology is an instructor-managed Wi-Fi network; each robot also has
a temporary setup AP for first-time provisioning and recovery.

## Current development configuration

Both tracked CycloneDDS profiles currently use ROS domain 42, CycloneDDS RMW,
and multicast discovery. This is a development default for one robot/PC pair,
not the final multi-team workshop policy.

Pi helper: source src/robot_station/config/env_robot.sh

PC helper: source src/robot_station/config/env_station.sh

For a workshop, the robot and its paired PC must receive the same assigned
ROS_DOMAIN_ID. Different student teams must receive different domain IDs
unless they intentionally operate in one shared ROS graph. The onboarding
workflow will configure this automatically. Do not edit XML by hand.

## Recommended network topology

1. Instructor-managed workshop router/AP is the primary network.
2. DHCP assigns current addresses; no static address is assumed.
3. Client isolation is disabled and multicast is permitted.
4. A robot with no saved Wi-Fi profile starts its unique temporary setup AP.
5. A local page accepts Wi-Fi credentials and team pairing information.
6. The robot rejoins the workshop network and advertises its unique hostname.
7. The PC discovers the robot and configures its own ROS environment.

See [network onboarding design](06-network-onboarding-design.md) for the full
multi-robot design, security requirements, and decisions awaiting lab checks.

## Hostnames and discovery

Each clone will generate a unique robot ID and hostname at first boot, such
as ugv-a7k29f / ugv-a7k29f.local. mDNS is used for human-friendly robot
discovery and the onboarding/status page. It does not replace DDS discovery.

The student should not normally enter a PC IP address. CycloneDDS multicast
discovery handles the ROS participants when the LAN permits it. A generated
unicast peer list using a hostname or current IP is an advanced fallback only
when multicast is blocked but peer-to-peer unicast is allowed.

## Multiple robots on one lab network

A shared Wi-Fi network can contain multiple isolated ROS groups. The Pi and
PC for one team share one ROS_DOMAIN_ID; different teams use different IDs.
The current fixed domain 42 must not be the workshop-wide default.

## Multicast and Wi-Fi limitations

Guest Wi-Fi client isolation or multicast filtering may prevent DDS discovery
even when devices can access the internet. Unicast peer configuration cannot
bypass client isolation. Use the instructor-managed AP with isolation
disabled, or a direct isolated network.

## WSL2 station notes

Default WSL2 NAT networking can prevent a Raspberry Pi on the LAN from
reaching ROS nodes inside WSL. Mirrored networking is the intended setup for
this development environment, but must be verified on the supported Windows/
WSL release. mDNS resolution and Windows Firewall behavior must be included
in the PC acceptance tests.

## Current implementation status

The unique identity provisioning, setup AP, onboarding page, mDNS advertisement,
PC discovery helper, team/domain allocation, and runtime unicast fallback are
design items and are not implemented yet. The tracked CycloneDDS XML remains
a simple multicast profile.

## Acceptance checklist

- [ ] Pi and PC join the same reachable workshop LAN.
- [ ] Robot identity and hostname are unique after SD cloning.
- [ ] Setup AP SSID and credentials are unique per robot.
- [ ] Pi and paired PC receive the same ROS domain ID.
- [ ] Different teams do not discover each other's ROS graph.
- [ ] PC discovers the robot through mDNS/service discovery.
- [ ] PC sees Pi ROS topics and Pi sees PC test messages.
- [ ] DHCP address changes do not require source edits.
- [ ] Runtime unicast fallback works only when multicast is blocked but
      unicast peer-to-peer traffic is allowed.
