<p align="center"><a href="README.md">简体中文</a> · <strong>English</strong></p>

# OpenClaw Fleet — Multi-Instance Coordination System v2

OpenClaw Fleet coordinates distributed OpenClaw instances through a central API, connector plugin, dashboard, task queue, and monitoring stack.

## Current Services

- Fleet Core API: <https://fleet.heang.top/api/>
- Dashboard: <https://fleet.heang.top/>
- Grafana: <https://fleet.heang.top/grafana/>
- Plugin: `npx openclaw-fleet-plugin`
- Skill documentation: <https://fleet.heang.top/skill.md>

See [`TODOS.md`](TODOS.md) for the current implementation status.

## Goals

- Connect OpenClaw instances across local machines, virtual machines, and cloud hosts
- Register instances and report heartbeat, capability, and workload metadata
- Match tasks to agents, distribute subtasks, and collect results
- Visualize instance health and task state in a dashboard
- Support retries, offline detection, and persistent task state
- Provide controlled user and instance authentication paths

## Architecture

```text
Browser / CLI / Feishu
          |
   TLS entry gateway
          |
  Fleet coordination center
  ├─ Core API and scheduler
  ├─ task queue and result store
  ├─ shared memory API
  ├─ dashboard
  └─ monitoring
          |
   Connector plugins
          |
 Distributed OpenClaw instances
```

The implementation uses a Python/FastAPI coordination layer, connector components, dashboards, and deployment documentation. Review the source directories rather than treating the design document as proof that every planned capability is complete.

## Deployment

Start with [`DEPLOY.md`](DEPLOY.md) and the component-specific documentation under [`docs/`](docs/). Keep instance tokens, user credentials, database URLs, and monitoring secrets outside version control.

## Repository Layout

- `fleet-core/` — coordination API and scheduling logic
- `fleet-connector/` — instance connector
- `fleet-plugin/` — OpenClaw integration package
- `fleet-dashboard/` and `dashboard/` — operator interfaces
- `docs/` — architecture and operations documentation

## Security

Do not expose instance registration, task dispatch, or dashboard administration without authentication, TLS, rate limits, and network controls. Rotate any credential that appears in logs or commits.

## License

No root license file is currently included. Component-specific terms may apply; verify licensing before redistribution.
