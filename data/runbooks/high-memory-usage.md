# High Memory Usage

## Overview
A service that uses more and more memory can be slowed down or killed by the operating system. This usually points to a memory leak or an oversized cache.

## Symptoms
- Memory usage climbing steadily over hours
- Service restarts with "Out of memory" in the logs
- Slow responses caused by heavy garbage collection

## Diagnosis
1. Check the memory usage trend for the last 24 hours.
2. Look for a recent deployment that changed caching or data loading.
3. Check the logs for "OutOfMemory" or "killed" messages.

## Resolution
1. Restart the affected service to free memory as a short-term fix.
2. Reduce the cache size setting if the cache is oversized.
3. Report a suspected memory leak to the development team.

## Risks
Restarting interrupts requests for a short time. The problem will return if the leak is not fixed.

## Escalation
If memory climbs again within one hour of a restart, escalate to the service owner.