# Database Connection Pool Exhaustion

## Overview
Services keep a limited pool of database connections. When every connection is in use, new requests wait and then fail. This is a common cause of HTTP 500 errors in services that depend on a database, such as the payment service.

## Symptoms
- HTTP 500 errors from the affected service
- Log messages such as "Database connection timeout" or "Connection pool exhausted"
- Warnings such as "Retry limit exceeded"
- Active connections close to the configured maximum pool size
- Latency rising sharply before errors begin

## Diagnosis
1. Search the service logs for "connection pool exhausted" and "connection timeout".
2. Check the database diagnostics for active connections versus the maximum pool size.
3. Check whether a recent deployment or traffic spike happened just before the errors started.
4. Confirm the database server itself is healthy and not overloaded.

## Resolution
1. If active connections are at the pool maximum and the database server is healthy, increase the pool size by a small step (for example, from 20 to 40).
2. If connections are stuck and never released, restart the service to release them.
3. After the change, watch the error rate for 10 minutes to confirm recovery.

## Risks
Increasing the pool size raises load on the database. Never exceed the database server's maximum connection limit. Restarting a service briefly interrupts requests.

## Escalation
If errors continue after the pool size is increased, escalate to the database on-call engineer.