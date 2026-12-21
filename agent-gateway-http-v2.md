# CronCommander Agent-Gateway HTTP API v2

## 1. Scope

This specification defines the request-oriented contract between `cc-agent`
and `cc-listener`. HTTP v2 directly replaces WebSocket v1 before the first
production launch.

All production requests use HTTPS and JSON. Plain HTTP is permitted only for
explicitly configured local development.

## 2. Common behavior

- Base URL example: `https://gateway.croncommander.com`
- Request and response media type: `application/json`
- Maximum request body: 1 MiB
- Agent authorization: `Authorization: Bearer <agent-token>`
- Successful report responses mean the database transaction committed.
- Error responses use `{ "error": "description" }`.
- Credentials never appear in URLs or logs.

## 3. Registration

`POST /api/v2/agents/register`

Header:

```http
X-CC-API-Key: <workspace-bootstrap-key>
```

Request:

```json
{
  "hostname": "worker-01",
  "os": "Ubuntu 24.04",
  "executionMode": "user",
  "isRoot": false,
  "version": "1.2.3"
}
```

Response:

```json
{
  "agentId": "11111111-1111-4111-8111-111111111111",
  "agentToken": "cca_example",
  "pollIntervalSeconds": 60,
  "pollJitterSeconds": 30
}
```

The workspace key authorizes initial enrollment. Polls and reports use only
the agent token. A hostname must be unique within its workspace. An existing
registration is protected even while the host is offline. A different
installation receives `409` without any identity or credential in the response.

### Optional enrollment retry v1

Before the first POST, a supporting agent generates 32 cryptographically
random bytes and saves them privately. Send them as canonical unpadded
base64url in `X-CC-Enrollment-Secret` on registration only. A malformed
value returns `400`. Keep this secret out of URLs, logs and images.

If a response is lost, retry with the same secret, hostname and current key
for the same workspace. The gateway returns the original agent ID and token
without another enrollment or token rotation. Replace the pending secret with
the returned credentials in durable private state. Never share that state
between installations.

Agents without the header, including 2.4.0, may still enroll an unused name.
An existing agent with saved credentials continues polling without a new
registration. Older gateways allowed replacement by hostname alone. This
permission is revoked. Deploy the updated gateway fleet before relying on
retry recovery or monitor mode. If an old client loses its first response,
restore the original state if available or coordinate a unique name with
the workspace administrator. A new hostname represents a new agent.

`version` is the agent binary build version. It is optional for compatibility
with agents deployed before version reporting was added, and is limited to 50
characters after control-character removal and whitespace trimming.

## 4. Heartbeat and desired-state poll

`POST /api/v2/agents/{agentId}/poll`

Request:

```json
{
  "manifestVersion": "previous-sha256-version",
  "timeZone": "Europe/Madrid",
  "version": "1.2.3"
}
```

Changed response:

```json
{
  "manifestVersion": "current-sha256-version",
  "timeZone": "Europe/Madrid",
  "changed": true,
  "jobs": [
    {
      "jobId": "22222222-2222-4222-8222-222222222222",
      "cronExpression": "*/5 * * * *",
      "command": "/opt/jobs/collect-metrics"
    }
  ]
}
```

Unchanged response:

```json
{
  "manifestVersion": "current-sha256-version",
  "timeZone": "Europe/Madrid",
  "changed": false,
  "jobs": []
}
```

Every authenticated poll updates persisted agent liveness. Agents wait a
uniformly random 30-90 seconds between successful polls and randomize their
initial delay. Agents also include their current binary `version` so upgrades
are reflected without requiring re-registration. As in registration, this
field is optional for compatibility and limited to 50 normalized characters.

The optional `timeZone` is the current host zone. Send `UTC` or a recognized
IANA area/location name up to 64 characters. A poll confirms the accepted
value by echoing it in the response. Missing, invalid or unsupported values
leave the zone unconfirmed, clear any prior confirmation and do not interrupt
polling. Do not infer the zone from the gateway's local clock.

### Optional monitor mode v1

An agent can send `"executionMode": "monitor"` at registration and on every
poll. This permits inventory and heartbeat reporting only. A managed agent
can enter monitor mode through an authenticated poll. Omitting the field or
requesting `user` or `system` cannot switch the same identity back to managed
mode. A monitor poll returns `changed: false`, an empty `jobs` array, the
empty manifest version and no drift challenge. Delivery of buffered reports
from an earlier managed session remains possible.

Monitor agents must ignore any manifest or challenge from an older gateway.
They must never apply a manifest or clear local schedules. Entering this mode
does not stop existing host cron entries. A new managed identity requires
explicit operator action.

The manifest is deterministic and contains only enabled jobs that are eligible
for the client's current plan: 10 per agent on Free, 25 on Starter, 100 on Pro,
and unlimited on Agency. Global jobs count toward the limit on every target
agent. A downgrade does not delete definitions; excess jobs remain in the
control plane with an `OVER_LIMIT` status and are omitted from the manifest
until capacity becomes available.

Agents may advertise `driftVersion: 1`. A participating gateway can return an
optional `drift` challenge on changed or unchanged polls. See
[managed entry observation v1](managed-crontab-observation-v1.md). Omission
leaves the normal poll unchanged and conveys no statement about host state.

## 5. Cron discovery reports

`POST /api/v2/agents/{agentId}/discovery-reports`

Headers:

- `Authorization: Bearer <agent-token>`
- `Idempotency-Key: <uuid-v4>`

Request:

```json
{
  "scannedAt": "2026-06-11T08:30:00Z",
  "jobs": [
    {
      "cronExpression": "0 0 * * *",
      "command": "/usr/local/sbin/wordpress-db-backup",
      "runAsUser": "root",
      "sourceFile": "/etc/cron.d/wordpress",
      "lineNumber": 4
    }
  ]
}
```

Created response:

```json
{
  "discoveryReportId": "0fb80bea-619c-4ebc-9a2b-0cc3eb327eee",
  "duplicate": false,
  "discoveredCount": 1
}
```

Duplicate event response uses `200 OK` and returns the original report ID with
`duplicate: true`. A newly committed report uses `201 Created`.
The agent persists the event ID and payload before delivery and reuses both
until a successful response is received.

The report is a full snapshot of cron entries visible to the agent at scan
time. The gateway computes a stable fingerprint from the agent, schedule,
command, user, and source file. Repeated observations update `last_seen`
instead of creating duplicate review items.

Limits:

- At most 1,000 jobs per report.
- Request body at most 1 MiB.
- `cronExpression`: required, at most 100 characters.
- `command`: required, at most 4,096 characters and no null character.
- `runAsUser`: optional, at most 255 normalized characters.
- `sourceFile`: required, at most 512 normalized characters.
- `lineNumber`: positive when provided.

The agent must not report CronCommander-managed wrapper entries. User mode
scans the current user's crontab. System mode additionally scans
`/etc/crontab` and regular files in `/etc/cron.d`, excluding
`/etc/cron.d/croncommander`.

Import is a control-plane action performed in `cc-server`, not by this
endpoint. A discovered entry remains reviewable until it is imported or
ignored. Import creates an agent-targeted managed job disabled by default so
the original unmanaged cron entry and the managed definition cannot execute
simultaneously.

## 6. Execution reports

`POST /api/v2/agents/{agentId}/execution-reports`

Header:

```http
Idempotency-Key: 33333333-3333-4333-8333-333333333333
```

The body is the canonical payload in `execution-report-v1.md`.

First successful persistence returns HTTP `201`:

```json
{
  "executionId": "44444444-4444-4444-8444-444444444444",
  "duplicate": false
}
```

Retrying the same event ID for the same agent returns HTTP `200` with the
original execution ID and `"duplicate": true`.

The agent must write reports to its durable local spool before acknowledging
local receipt. It removes a report only after a `2xx` gateway response.
Transient failures use exponential backoff with jitter. Permanent `4xx`
payload rejections, except `401`, `408`, and `429`, may be quarantined for
operator inspection.

## 7. Status codes

| Status | Meaning |
|---|---|
| `200` | Registration, poll, or duplicate event succeeded |
| `201` | New execution or discovery report committed |
| `400` | Malformed request or idempotency key |
| `401` | Missing, invalid, or rotated credential |
| `409` | Hostname already enrolled, agent limit reached or idempotency conflict |
| `413` | Request body exceeds the configured limit |
| `429` | Throttled. Respect `Retry-After` and retry with backoff |
| `5xx` | Transient gateway failure; retry with backoff |

On `401`, stop using the rejected token. A new enrollment attempt still
requires the workspace key and cannot reclaim an existing name without
the original proof. On registration `409`, check the configured name,
original state and plan limit. Preserve queued reports. On `429`, keep
credentials and the pending registration secret. The gateway supplies
`Retry-After` in seconds. Use jittered backoff if the header is absent.
