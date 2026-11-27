# Payments

## Status: not live-tested
The DPO Pay provider is built against DPO's published v6 XML API (`createToken`, `verifyToken`; endpoint `https://secure.3gdirectpay.com/API/v6/`; result code `000` = paid, `900` = not yet paid, `901` declined, `904` cancelled) and is covered by unit tests with the provider mocked. **It has never been run against DPO's servers**, because that needs merchant credentials (Company Token and Service Type) that only DPO can issue after onboarding.

## What was and was not verified about Botswana
DPO Group announced its expansion into Botswana in 2017 (acquiring Virtual Card Service). I could not find a DPO page confirming **BWP as a supported settlement currency** or which Botswana payment methods are enabled. **Confirm both with DPO during onboarding** before relying on it. If DPO cannot take BWP, add another provider class in `apps/payments/providers.py` (the interface is two methods: `start` and `verify`) and set `PAYMENT_PROVIDER`.

## Flow
1. Student presses Subscribe → `PaymentTransaction` + pending `StudentSubscription` created (amount copied from the plan).
2. Provider `start()` returns the hosted payment URL; the student pays on the provider's page. We never see card details.
3. The provider sends the student to `/payments/return/<id>/`. We ignore its query string and call `verifyToken` server-to-server, then `finalize()`: checks amount and currency, activates the subscription, and (for an upgrade plan) moves the student's level.
4. `finalize()` is idempotent; a later "failed" report cannot undo a confirmed payment.

## Webhook (`POST /payments/webhook/<provider>/`)
JSON `{event_id, reference, status, amount, currency}` with header `X-Signature: hex(HMAC-SHA256(body, PAYMENT_WEBHOOK_SECRET))`. Unsigned or wrongly signed requests get 401 and change nothing; with no secret configured everything is rejected. `WebhookEvent(provider, event_id)` is unique, so a replay is applied once. DPO's v6 flow relies on the redirect plus `verifyToken`, so this endpoint is for providers that push signed notifications and for testing.

## Sandbox
`PAYMENT_PROVIDER=sandbox` shows a fake payment page. It only works when `DEBUG` is on or `PAYMENT_SANDBOX_ENABLED=true`. **Never set that in production**, or anyone could grant themselves a subscription.

## Going live checklist
- [ ] DPO merchant account, BWP confirmed
- [ ] `DPO_COMPANY_TOKEN`, `DPO_SERVICE_TYPE`, `PAYMENT_PROVIDER=dpo` set on the host
- [ ] A real payment of the smallest plan, end to end, then a failed one and a cancelled one
- [ ] Check the amount in the staff Payments page matches the provider's dashboard
