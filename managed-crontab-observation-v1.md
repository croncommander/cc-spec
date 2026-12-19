# Managed entry observation v1

Optional extension to [HTTP v2](agent-gateway-http-v2.md). It reports a
comparison against the managed entries last successfully installed by the
agent in system mode. This is agent-reported evidence. It does not attest
to the integrity of the machine, cover unmanaged cron entries or authorize
any change on the host.

## Poll

The [poll request](fixtures/drift-v1/poll-request.json) includes the integer
`driftVersion` set to 1. Without this capability the gateway must omit
`drift`. A capable agent must accept a response without a challenge.
A [challenge](fixtures/drift-v1/poll.json) contains version 1, a UUID v4
`observationId` and an RFC 3339 UTC `expiresAt`. It can appear even when
`changed` is false and `jobs` is empty. The window is five minutes.
The request concerns the returned manifest version, workspace and agent
registration. A replacement challenge supersedes the earlier outstanding one.

## Report

`POST /api/v2/agents/{agentId}/drift-reports`

Use the agent bearer token, JSON and `Idempotency-Key: <observationId>`.
The body has integer `version` 1, `manifestVersion` from the poll,
`observedAt` in RFC 3339 UTC within the challenge window (up to 60 seconds
of clock skew), `mode` equal to `system` and one of the following results.

- [COMPLETE](fixtures/drift-v1/complete.json) includes nonnegative integer
  `unexpectedCount` and exactly one entry per eligible job. Each entry
  carries a unique canonical `jobId`, one expected fingerprint and an
  `observed` array with one fingerprint for every occurrence, including
  identical duplicates. An empty array indicates a missing entry. Only the
  count of unexpected managed wrappers is transmitted.
- [UNKNOWN](fixtures/drift-v1/unknown.json) omits counts and entries.
  Supply one `reason` from `NO_BASELINE`, `APPLY_FAILED`, `READ_FAILED`,
  `UNSAFE_SOURCE`, `CHANGED_DURING_READ`, `AMBIGUOUS` or `LIMIT`.
  It cannot establish a match or resolve a previous mismatch.

Fingerprints are opaque 64-character lowercase hexadecimal values. Compare
only the expected and observed fingerprints for a single job in the same
report. Never transmit raw lines, commands, secrets, file paths or stderr.
Maximum request body: 1 MiB. Maximum 1,000 entries and 1,000 total
occurrences including unexpected wrappers. Use `UNKNOWN` with `LIMIT`
instead of sending partial evidence.

## Receipt

A committed report returns [201](fixtures/drift-v1/accepted.json).
An identical authenticated retry of the same bytes and key returns
[200](fixtures/drift-v1/duplicate.json) with `duplicate` true. A duplicate
does not create another finding. A different body under the same key,
a stale challenge or a changed scope is rejected. Invalid shape, failed
authentication, conflicts and oversized bodies use the HTTP v2 error
format with status 400, 401, 409 and 413 respectively.
