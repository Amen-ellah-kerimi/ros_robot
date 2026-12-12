# Network onboarding and multi-robot design

## Goals

A student must be able to prepare a PC, power on a cloned Ubuntu Server robot,
connect it to the workshop network, identify it, pair it with the PC, and start
ROS 2 without editing XML, knowing DHCP addresses, or using a monitor/keyboard
on the Pi.

The design must work with multiple cloned robots and multiple student teams
on one physical workshop LAN.

## Network topology: two complementary paths

### Primary: instructor-managed workshop Wi-Fi

Use a dedicated workshop router/AP as the normal operating network:

- DHCP enabled; no static addresses required.
- Client isolation disabled.
- Multicast allowed between wireless clients.
- Internet access optional once dependencies are installed.
- Prefer a managed 5 GHz-capable AP where all student devices support it;
  validate coverage and capacity with the expected number of robots.

Both robot and PC join this network. The robot obtains an address through DHCP.
The address may change without requiring a source/configuration edit.

### Fallback: per-robot setup access point

A robot with no valid saved workshop Wi-Fi configuration starts a temporary
setup AP. A student connects from a phone or laptop and opens the local
onboarding page. Do not depend on captive-portal auto-opening; show the exact
local URL and a QR code in the printed instructions and on the robot label.

Suggested isolated setup subnet: 192.168.4.0/24, with the robot at
192.168.4.1. This address is only for the isolated setup AP, not its address
on the workshop LAN.

After credentials are submitted:

1. Validate input and attempt to join the requested network.
2. Show progress and a timeout/retry option.
3. On success, stop the temporary AP unless concurrent AP/client mode has
   been verified and deliberately selected.
4. Display the robot ID, hostname, current LAN address, signal, and network
   status.
5. If joining fails, return to setup AP mode without losing the ability to
   retry.

If the saved network later becomes unavailable, retry with backoff and expose
the setup AP again after a defined failure window. A deliberate recovery action
should also be documented.

### Wi-Fi driver constraint

Do not assume one Wi-Fi radio can reliably operate as AP and client
simultaneously. Verify the exact Pi model, wireless chipset, driver, and
supported interface combinations first. The safe initial implementation is
AP-to-client mode switching, not simultaneous AP+STA.

## Per-clone identity: avoid hostname and AP collisions

Every SD-card clone generates a unique robot identity on first boot. The
identity must not be baked into the golden image.

Example identity:

| Property | Example |
|---|---|
| Robot ID | ugv-a7k29f |
| Linux hostname | ugv-a7k29f |
| mDNS name | ugv-a7k29f.local |
| Setup SSID | UGV-Setup-a7k29f |
| Setup AP credentials | Unique random password per robot |
| ROS domain | Assigned to the student/team pairing |

Generate a random short suffix from a cryptographically secure random source
and persist it under /etc/robot/identity. Set the hostname from that ID.
Regenerate /etc/machine-id and SSH server host keys for every clone as part
of first-boot provisioning. Do not regenerate these on every reboot.

The AP SSID includes the robot ID, so students can distinguish nearby robots.
Generate a unique AP password per robot and display it only during local
provisioning / on a printed QR label. Do not ship a shared default password.

Avoid keeping every setup AP active throughout the workshop. Once provisioned,
disable it. This reduces unnecessary beacon traffic and channel contention.
If many robots need provisioning simultaneously, use the instructor router
for normal operation and provision robots in manageable batches.

A group of APs is not automatically a beacon-flood attack. The practical
workshop risks are airtime contention, channel overlap, and users selecting
the wrong AP. Unique SSIDs and temporary AP operation mitigate confusion and
reduce unnecessary radio traffic.

## Discovery: hostname first, IP address only as diagnostic data

Install and configure mDNS/Avahi on the robot to advertise its unique hostname
and a small onboarding/status service, for example _ugv-onboard._tcp.local.

The PC discovery helper should:

1. Browse for robot onboarding services.
2. Show robot ID, hostname, current IP, and service health.
3. Let the student select the robot they physically have.
4. Retrieve the robot's advertised pairing information.
5. Configure the PC's local ROS environment for that robot/team.

Use ugv-a7k29f.local as a human-friendly address where mDNS is supported.
Do not treat .local resolution as guaranteed on every Windows/WSL network;
test it on the supported PC setup. Provide the current DHCP IP in the page as
a diagnostic fallback, not as a value students need to type into source XML.

mDNS is for finding the robot and its web/status service. It does not replace
DDS discovery or carry ROS topics.

## ROS 2 domain isolation for workshops

A shared physical Wi-Fi network must not mean all student teams share one ROS
graph. The current fixed domain 42 is suitable for initial two-device tests,
but must not remain the workshop default when multiple robot/PC pairs share
the LAN.

Assign a ROS domain ID per student/team pair:

- The robot and its paired PC use the same domain ID.
- Different teams use different domain IDs.
- An intentional multi-robot team shares one domain ID among its participating
  robots and PCs.
- The instructor keeps a simple roster mapping team/robot to domain ID.
- Choose IDs from a validated safe range (for example 0–101) and prevent
  duplicate assignment within one workshop.

The onboarding page can ask for a short team/pairing code or let the student
select a preassigned team. The PC helper obtains the same domain assignment
from the selected robot. Students should not manually edit CycloneDDS XML.

Domain IDs provide ROS graph separation, not authentication or encryption.
Do not use them as a security boundary.

## DDS discovery policy

### Normal path

Use CycloneDDS multicast discovery on the workshop LAN. No peer IP or PC
hostname is needed in the normal case. Both machines use the same selected
ROS domain and RMW implementation.

### Fallback path

If the AP blocks multicast but permits unicast between clients, the setup
service can generate a runtime CycloneDDS peer configuration using the
selected peer's current hostname or IP. CycloneDDS supports hostnames as
well as numerical addresses in its peer list.

This configuration must be generated outside the tracked source tree (for
example under /var/lib/robot/network/ on the Pi and a user config directory
on the PC), and must be refreshed when DHCP addresses change. It must never
write lab-specific addresses into committed XML.

If client isolation blocks all peer-to-peer traffic, neither multicast nor
unicast DDS peers will solve it. Use the instructor router with isolation
disabled, or a direct isolated robot-PC network.

## Network manager implementation decision

Do not install NetworkManager until the current Pi image has been inspected.
Ubuntu Server may use Netplan with systemd-networkd. Only one service should
own the wireless interface.

Preferred candidate: standardize the released image on NetworkManager if the
actual Pi Wi-Fi driver supports stable client and AP operation. It offers
connection profiles and AP/client switching through one manager.

Alternative: retain networkd/Netplan and implement a carefully tested
hostapd + dnsmasq + wpa_supplicant setup. Do not let NetworkManager and
networkd independently control the same Wi-Fi interface.

## Onboarding page requirements

The page should expose:

- Robot ID and hostname.
- Current mode: setup AP / joining network / connected / offline.
- Wi-Fi scan results (SSID and signal; never reveal stored passwords).
- SSID and password entry.
- Team/pairing selection or code.
- Current LAN IP and mDNS hostname after connection.
- Network and ROS/DDS health checks.
- A safe retry/recovery action.

The page must never provide a general shell, arbitrary command execution, or
unauthenticated access to stored Wi-Fi secrets. Validate and bound all inputs.
Use a local-only service with least privilege; privileged network operations
must be narrowly scoped.

## Student journey

1. Install Ubuntu/ROS prerequisites and clone the repository on the PC, or use
   the instructor-provided flash drive.
2. Build the station profile.
3. Power on the robot.
4. Join its uniquely named setup AP if it has not been provisioned.
5. Open the printed local URL / QR code and enter the lab Wi-Fi credentials.
6. Select or enter the team pairing code.
7. Wait for the robot to join the lab network and display its hostname/IP.
8. Run the PC discovery helper and select the matching robot.
9. The helper configures the PC's ROS domain and DDS environment.
10. Run the station and follow the staged integration tests.

## Decisions to validate in the lab

- Exact Raspberry Pi model, Wi-Fi chipset, and AP support.
- Ubuntu Server release, Netplan renderer, and current network services.
- Whether NetworkManager can become the single network manager on the golden
  image without breaking the existing installation.
- Workshop router capacity, multicast support, and client-isolation settings.
- mDNS discovery from the supported PC OS and WSL2 mirrored networking.
- Number of simultaneous robots and expected team topology.
- Final pairing-code and ROS domain allocation policy.


## Breakthrough decision: student-controlled robot enrollment and pairing

### Problem statement

The workshop distribution process cannot be treated as a trusted source of robot-to-team assignments. The professor may hand out arbitrary Raspberry Pis/SD cards, students may pick up any available robot, and several identical robots may boot simultaneously. Unique hostnames and AP SSIDs solve naming collisions, but they do not prove that a student has connected to the physical robot directly in front of them.

The system must establish a reliable physical-to-digital identity and preserve it across setup AP mode, workshop Wi-Fi, PC discovery, and ROS 2 operation. The professor must not be a required coordinator or trusted dependency.

### Core decision

Build a **self-service Robot Enrollment and Pairing System**. Robots self-identify; students discover and claim the robot physically in front of them; the enrollment system assigns ownership and ROS configuration. No preassigned professor-managed team/robot mapping is required.

Separate four responsibilities:

1. **Identity:** identify the physical robot unambiguously.
2. **Networking:** connect that robot to the workshop LAN.
3. **Pairing/ownership:** associate the robot with the student team and its operator PC(s).
4. **ROS configuration:** allocate the correct ROS domain and namespace to the enrolled robot/team.

### Physical-to-digital identity

Each robot receives a permanent, robot-specific label physically attached to the robot. The label/QR must correspond to the provisioning identity on that robot's SD card.

Example (illustrative only):

| Field | Example |
|---|---|
| Robot ID | `UGV-7K29F` |
| Hostname | `ugv-7k29f` |
| mDNS name | `ugv-7k29f.local` |
| Setup AP SSID | `UGV-Setup-7K29F` |
| Pairing secret | Unique high-entropy per-robot secret/code |
| ROS namespace | `/ugv_7k29f` |

The QR can encode the unique setup Wi-Fi connection details and/or a robot-specific onboarding URL. A separate pairing secret/code authorizes claiming. Do not rely on SSID, hostname, QR-visible robot ID, or signal strength alone as proof of ownership.

The golden image must not contain one shared identity or pairing secret. Each prepared clone needs a matching unique provisioning record and physical label. If students clone/install the common project themselves, the per-robot provisioning identity must still be supplied/generated through a controlled process.

### Student-controlled workflow

1. Student locates the label on their physical robot.
2. Student scans its QR and connects to that robot's unique setup AP. This avoids selecting from a list of similarly named nearby APs.
3. The onboarding page prominently displays the robot ID. Student checks it against the physical label before making changes.
4. Student enters workshop Wi-Fi credentials and submits the robot-specific pairing secret/code.
5. Robot joins the workshop LAN, keeps its permanent identity, advertises its service through mDNS, and shuts down the temporary AP (unless a validated recovery policy requires it).
6. Student PC discovers available robots, but does not automatically select the first discovered device.
7. Student scans the robot QR again or enters its pairing code. The PC resolves and verifies that exact robot ID and completes an authenticated claim.
8. Enrollment assigns a ROS domain ID and namespace; the robot and all authorized operator PCs receive the same configuration.
9. Station performs identity, network, ROS discovery, and safety checks before allowing the student to start the application.

If a student accidentally connects to a neighboring robot's AP, the displayed robot ID will not match the label. The student can disconnect without changing its configuration.

### Ownership and enrollment authority

- Students claim available robots themselves; no professor roster is required.
- A robot must not be silently claimed by a second team while already owned.
- Claim/release/re-enrollment must be explicit and recoverable.
- Support multiple authorized PCs for one team/robot where the workshop needs it.
- A pairing secret proves access to the intended robot; the enrollment service records the resulting owner/team and authorized operator(s).
- Define a safe recovery/reset process for abandoned claims without reflashing the SD card.
- Do not expose saved Wi-Fi credentials or provide general shell/command execution through onboarding.

### ROS domain allocation

ROS domain assignment is a result of successful enrollment, not a value each Pi randomly chooses.

- The robot and its paired operator PC(s) use the same `ROS_DOMAIN_ID`.
- Different teams receive different domain IDs by default.
- A team intentionally operating multiple robots may place them in the same domain, while keeping unique robot namespaces and node names.
- Domain IDs isolate ROS graphs; they are not authentication, encryption, or a security boundary.
- The current fixed domain 42 remains a development default only, not the workshop allocation policy.

**Coordination requirement:** independent student PCs cannot safely allocate globally unique domain IDs by each maintaining unrelated local registries. For a multi-team workshop, use one authoritative allocation mechanism: a small enrollment coordinator/service on the lab LAN, or another explicitly agreed shared atomic registry. The coordinator is a technical service, not the professor. If no shared coordinator is available, the design must define a collision-safe alternative before implementation; do not pretend independent local allocation guarantees uniqueness.

The allocation service should reserve IDs atomically, reject duplicates, persist assignments, and support controlled release/reassignment. Validate the usable domain range against the ROS 2 distribution and deployment constraints.

### Discovery versus pairing

- mDNS/Avahi advertises robot identity and onboarding/status service on the LAN.
- Discovery returns candidates; it does not establish ownership.
- Pairing verifies the selected robot's identity and authorization secret.
- The PC must match the exact requested Robot ID and fail closed if it cannot find or authenticate that robot.
- DHCP IP addresses are diagnostics/runtime connection data, never hard-coded source configuration.
- mDNS failure must produce a clear diagnostic and a supported fallback; it must not cause the station to select another robot.

### Failure cases and expected behavior

| Scenario | Required behavior |
|---|---|
| Student joins a neighboring robot's setup AP | Show a clear Robot ID mismatch; do not apply configuration until confirmed. |
| Duplicate robot identity/hostname | Detect during provisioning/enrollment and reject the duplicate. |
| Two teams try to claim the same robot | Atomic claim: one succeeds; the other receives an explicit already-claimed response. |
| Two PCs try to claim the same team/robot | Follow explicit multi-operator authorization policy; never create conflicting ownership silently. |
| Domain ID already allocated | Reject and allocate another available ID. |
| mDNS does not resolve | Show diagnostics and use an explicit verified fallback; never guess a robot. |
| Wi-Fi provisioning fails | Keep/recover setup AP and allow retry without losing identity. |
| Robot reboots or loses Wi-Fi | Preserve identity and enrollment; reconnect/re-advertise without allocating a new domain. |
| Team abandons or swaps robot | Explicit release/reassignment flow with authorization and audit record. |
| ROS is broken | Network onboarding and identity service remain usable independently of ROS. |

### Updated architecture preference

- **Robot:** permanent identity, setup AP/network onboarding, mDNS/status advertisement, local enrollment agent, persistent assigned configuration.
- **Student PC/station:** discovery UI/CLI, physical robot verification, claim workflow, local ROS environment setup, health checks.
- **Enrollment coordinator (when multiple independent PCs participate):** shared ownership and atomic ROS domain allocation registry. It need not be professor-operated; it is a small technical service.

### Open decisions before implementation

1. Whether one PC per team is the normal case, or multiple student PCs must control one robot.
2. Whether the workshop LAN can host a small shared enrollment coordinator, and where it should run.
3. Exact QR contents and pairing-secret handling (printed secret, scratch-off code, or locally displayed one-time code).
4. How a claim is released, recovered, or transferred if a team swaps robots.
5. Whether the workshop has one robot per team or intentional multi-robot teams.
6. How domain allocation is persisted and synchronized if the coordinator becomes unavailable.
7. Exact Pi model/Wi-Fi support, Ubuntu network backend, and mDNS behavior remain hardware/lab validation tasks.

### Status

This is an architectural decision and design direction only. No enrollment service, pairing protocol, QR provisioning, coordinator, or dynamic ROS domain allocator has been implemented yet.


## Revised workshop direction: decentralized ROS domain allocation

### Why the design changed

The initial self-service enrollment discussion considered a shared enrollment coordinator to allocate ROS domain IDs atomically. That would add another machine and operational dependency at the workshop. The expected deployment is relatively small (approximately 5–10 robots), and the developer may not be present to manage the event.

The current preferred direction is therefore to prototype a **decentralized domain-allocation service**. Robots that have joined the same workshop Wi-Fi network coordinate with one another and compete for operational ROS domain IDs. This is a design proposal, not an implemented or formally proven protocol.

This revision supersedes the earlier preference for a mandatory central coordinator. A coordinator may remain a fallback if testing shows that decentralized allocation cannot meet the reliability requirements.

### Intended two-stage student workflow

1. The student completes network onboarding first. The local setup AP/Wi-Fi provisioning mechanism remains a separate non-ROS service and is not part of the domain allocator.
2. The robot and student PC join the same workshop Wi-Fi network.
3. The student runs a workshop setup command/launch workflow.
4. A coordination process on the robot joins a reserved **coordination ROS domain** shared by all robots participating in allocation.
5. Robots exchange allocation messages and contend for an available operational ROS domain.
6. The winning robot persists its allocation and reports its Robot ID, domain ID, namespace, and connection information.
7. The PC-side setup utility discovers and authenticates the intended physical robot, receives the allocation, and configures its own ROS environment and CycloneDDS settings.
8. The setup utility verifies robot/PC ROS communication on the allocated operational domain.
9. Only after successful allocation, pairing, and verification does the student start the normal robot application.

The intended student experience is one guided setup workflow, but allocation/pairing and operational robot startup must remain separate stages. A failed setup must not start the perception/control stack with an uncertain domain.

### Coordination and operational ROS contexts

- Reserve one ROS domain ID exclusively for workshop coordination (example only: domain 19).
- Keep that coordination domain out of the operational allocation pool.
- Each robot runs a coordination process/context on the shared coordination domain.
- After allocation, the robot's operational ROS nodes run in a separate ROS context/process using the allocated operational domain ID.
- The PC-side setup utility similarly uses the coordination/discovery path to obtain the allocation, then launches or configures its operational station on the matching domain.
- Do not assume one ordinary ROS node can transparently participate in multiple domains through one ROS context. If both domains are needed concurrently, use separate ROS contexts/processes and verify the selected rclpy/rclcpp and RMW behavior.
- The coordination process should be small and independent of camera, inference, motor control, and other operational nodes.

### Reservation protocol direction

The proposed allocator borrows ideas from Wi-Fi CSMA/CA and RTS/CTS (request, reservation/grant, acknowledgement, backoff, and timeout), but it is **not** IEEE 802.11 RTS/CTS and must not be described as providing the same guarantees.

A candidate high-level exchange:

1. A robot has a persistent unique Robot ID and checks its saved allocation before requesting a new one.
2. If it has no valid allocation, it selects an operational domain candidate from a configured pool.
3. It announces an allocation intent/request on the shared coordination domain. Messages identify the requesting Robot ID, candidate domain, request/boot epoch or nonce, and protocol version.
4. Contenders observe requests for a defined contention window and use randomized backoff to reduce simultaneous transmissions.
5. Contenders apply a deterministic arbitration/tie-breaking rule to the requests they have observed. Random delay alone is not sufficient to guarantee a unique winner.
6. The winner announces a claim/grant for the candidate domain. Other contenders defer or move to another candidate.
7. The claim is acknowledged/confirmed and renewed as a lease while the robot remains active.
8. A robot that loses, detects a conflict, or cannot confirm its claim retries another candidate after backoff.
9. Expired leases may be reclaimed only after the protocol's timeout and conflict checks.
10. The allocator persists a confirmed assignment so ordinary reboot/restart does not cause needless domain changes.

Use one shared allocation topic (or a small, clearly defined set of topics) with the domain ID carried in the message; do not create a separate topic per candidate domain unless implementation/testing demonstrates a real benefit.

### Correctness requirements and limitations

- A domain is not discoverable from another operational ROS domain. All allocation traffic must use the common coordination domain or another shared network-level channel.
- The common coordination domain must be reachable by every participating robot during allocation.
- DDS discovery and message delivery are asynchronous. Not seeing a claim immediately does not prove a domain is free.
- Two robots can observe the same domain as free and request it simultaneously. A randomized delay reduces collision probability but is not, by itself, an atomic lock.
- The protocol needs deterministic arbitration, acknowledgements, retries, lease expiry, duplicate-claim detection, and explicit conflict recovery.
- A network partition or missed coordination messages can cause two groups to make incompatible decisions. The design must define fail-closed behavior and must not silently allow both robots to retain conflicting allocations.
- The system must not assume that a lease expiring proves the previous robot is physically powered off. Recovery policy must account for delayed messages and temporary Wi-Fi loss.
- Domain IDs provide graph isolation, not authentication, encryption, or access control. Robot pairing still requires authenticated identity.
- The operational domain pool and coordination domain must be validated against the ROS 2/DDS platform constraints and kept disjoint.

### Code organization direction

Keep ROS and non-ROS responsibilities separate:

- **ROS allocator implementation:** initially investigate robot_bringup/src/ as requested. If the allocator has its own lifecycle, interfaces, tests, or dependencies, prefer a dedicated ROS package rather than overloading bringup. Make this decision after inspecting the current package structure.
- **ROS launch entry point:** add a dedicated workshop allocation/setup launch file under the appropriate ROS package's launch/ directory.
- **ROS messages/services:** add explicit allocation request, claim, lease, status, and result interfaces to robot_interfaces if custom interfaces are needed.
- **PC-side setup:** implement the station-side discovery/pairing/configuration helper in robot_station or an appropriately scoped station utility.
- **Non-ROS network provisioning:** keep setup AP, Wi-Fi credentials, network manager configuration, and first-boot identity provisioning in separate scripts/services. Do not put AP management inside the ROS allocator.
- **Operational startup:** keep allocation/pairing separate from the normal robot launch. Start perception, control, and hardware integration only after the setup stage succeeds.

The allocator must not expose arbitrary shell execution or Wi-Fi credentials. Persist identity and allocation with appropriate file permissions and atomic writes.

### Planned validation before workshop use

Prototype and test with multiple independent Pi instances (or faithful isolated test instances) on the same AP:

- 2, 5, and 10 robots booting simultaneously.
- Randomized boot order and repeated cold starts.
- Two or more robots requesting the same candidate at the same time.
- Delayed, duplicated, reordered, and dropped coordination messages.
- One robot crashing immediately before/after claiming.
- Temporary Wi-Fi loss and recovery.
- Robot reboot with a valid persisted assignment.
- Duplicate Robot IDs or cloned identity records.
- PC discovery and pairing with the exact physical Robot ID.
- Coordination domain unavailable or multicast blocked.
- Operational domain communication between each robot and its paired PC.
- Confirm that different teams remain isolated and that intentional multi-robot teams can share a domain with unique namespaces.

Do not call the protocol workshop-ready until simultaneous-claim and failure tests demonstrate that duplicate operational-domain ownership is detected and safely resolved.

### Current status and deferred work

This is a planning decision only. No allocator, ROS node, launch file, custom interface, PC pairing tool, AP service, or network configuration has been implemented as part of this design update.

Immediate lab work remains Track A: inspect the actual Raspberry Pi, validate the camera, build the robot-side workspace, test PC-to-Pi ROS communication, stream camera frames, run YOLO inference, then integrate ROS/Arduino communication and robot control. Workshop automation is deferred until the physical integration path is working.
