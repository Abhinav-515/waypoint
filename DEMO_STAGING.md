# Waypoint staging demo (about 5 minutes)

Service: https://waypoint-staging-ru1d.onrender.com (free instance: open /health first to wake it, wait up to 60 s)

1. Show /docs (the FastAPI route list) and the render.yaml blueprint (secrets are names only).
2. Auth: call POST /v1/workflows without a token and show the 401.
3. Plain support question: POST /v1/workflows with a request and no order_id, show status completed.
4. Refund with human approval: POST /v1/workflows with order_id A1001 and show awaiting_approval, then POST /v1/workflows/{thread_id}/approval with approved true and show the simulated refund.
5. Persistence: GET /v1/workflows/{thread_id} shows the saved run.
6. Safety: staging uses its own Neon branch, and the SQL agent uses waypoint_readonly, whose DELETE is refused.
7. Results: /health 100 of 100 OK (p95 1387 ms); workflow route 6 of 6 OK (p50 5.4 s).

Quota note: each workflow call uses Gemini quota (about 20 per day on the free tier). Budget 4 to 5 calls for the demo.
