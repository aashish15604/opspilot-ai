# Payment Gateway Timeout

## Overview
The payment service calls an external payment gateway to charge customers. If the gateway is slow or unreachable, payments fail even though our own systems are healthy.

## Symptoms
- Log messages such as "Gateway request timed out" or "Upstream gateway unavailable"
- HTTP 504 or HTTP 502 errors on the payment endpoint
- Database and memory metrics look normal

## Diagnosis
1. Check the gateway provider's public status page.
2. Search the payment service logs for "gateway" timeout messages.
3. Confirm that database connections are normal, to rule out an internal cause.

## Resolution
1. If the gateway provider reports an outage, wait for the provider to recover and inform support teams.
2. Enable the retry queue so failed payments are retried later.
3. Do not change database or pool settings, because they are not the cause.

## Risks
Retrying too aggressively can create duplicate charges. Always use idempotency keys when retrying payments.

## Escalation
If the outage lasts more than 30 minutes, escalate to the payments team lead.