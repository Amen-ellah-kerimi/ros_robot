# Robot project documentation

Documentation for developers maintaining the ROS 2 workspace and students
assembling, configuring, testing, and learning from a workshop robot.

## Learning and deployment path

1. [Setup and build](01-setup-and-build.md)
2. [Networking](02-networking.md)
3. [Testing roadmap](03-testing-roadmap.md)
4. [SD-card release](04-sd-card-release.md)
5. [Student workshop guide](05-student-workshop-guide.md)
6. [Network onboarding design](06-network-onboarding-design.md) — first-boot Wi-Fi and robot discovery design.

## Design rules

- One repository and package graph; build only the packages needed per machine.
- No personal credentials, Wi-Fi secrets, or machine-specific IPs in source or
  the golden image.
- Robot safety must not depend on the PC, Wi-Fi, or a ROS node remaining alive.
- Every integration phase has a repeatable test and explicit pass criteria.
- A fresh clone must be configurable without editing source files.
