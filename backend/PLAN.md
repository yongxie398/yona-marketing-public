# Plan: Fix Resend Email ConnectionResetError (10054)

## Error Analysis

**Error**: `ConnectionResetError(10054, '远程主机强迫关闭了一个现有的连接。', None, 10054, None)`

This is a **Windows socket error (WSAECONNRESET)** meaning the remote host (Resend API server or an intermediary proxy/firewall) forcibly closed the TCP connection. This is a **transient network error** — not a permanent failure.

### Root Cause

The `_send_with_resend` method in [email_service.py:490-546](file:///e:/workspaces/ai_revenue_agent/yona-marketing/backend/app/services/email_service.py#L490-L546) has **zero retry logic**. When a transient network error occurs, the email is immediately marked as failed with no attempt to retry.

### Contributing Factors

1. **No retry logic**: Unlike the billing_retry_service and webhook_retry_service (which have exponential backoff with 5 retries), the email sending path has no retries at all
2. **No diagnostic logging for Resend**: The SendGrid method already has diagnostic logging for `WinError 10054` / `ConnectionResetError` (line 467), but the Resend method does not
3. **No timeout configuration**: The `resend` library uses `httpx` under the hood with default timeouts; no custom timeout is set
4. **No connection pooling/reuse awareness**: The Resend SDK may be reusing stale connections that get reset

## Changes

### 1. Add retry logic with exponential backoff to `_send_with_resend`

- Retry up to 3 times on transient network errors (`ConnectionResetError`, `ConnectionAbortedError`, `OSError` with errno 10054, `httpx` transport errors)
- Exponential backoff: 1s → 2s → 4s between retries
- Only retry on transient/network errors, NOT on API errors (400, 401, 403, 422, etc.)

### 2. Add diagnostic logging for `ConnectionResetError` in Resend method

- Mirror the existing SendGrid diagnostic logging (lines 467-472) for the Resend method
- Log possible causes: antivirus/firewall, proxy, Windows security policies

### 3. Add configurable timeout for Resend API calls

- Set a reasonable timeout (e.g., 30 seconds) for the Resend API call via `asyncio.to_thread` with `timeout`
- This prevents indefinite hangs if the connection is silently dropped

## Files to Modify

- `backend/app/services/email_service.py` — Add retry logic, diagnostic logging, and timeout to `_send_with_resend`

## Out of Scope

- Adding a persistent retry queue (like billing_retry_service) — this would be a larger architectural change
- Adding retry logic to other email providers (SendGrid, SES) — they can be addressed separately if needed
- Changing the `resend` library's internal httpx client configuration — not easily accessible
