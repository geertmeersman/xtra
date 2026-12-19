# Troubleshooting

## Enable Debug Logging

1. Go to **Settings > Devices & Services**.
2. Click the three dots for the Xtra integration.
3. Select **Enable Debug Logging**.

## Manual debug logging

Add the following to your `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.xtra: debug
    custom_components.xtra.client: debug
    custom_components.xtra.config_flow: debug
    custom_components.xtra.coordinator: debug
```

## Authentication errors

If you see a re-authentication notification:

1. Go to **Settings > Devices & Services**.
2. Click **Re-authenticate** on the Xtra integration.
3. Enter your email and password.
4. Enter the SMS code sent to your linked phone number.

This is needed when the B2C SSO cookies have expired (typically after several days/weeks of inactivity).

## SMS rate limiting

Azure B2C limits the number of SMS codes that can be sent in a short period. If you see a rate limit error during setup or re-authentication, wait a few minutes before trying again.

## Sensors show unavailable after restart

The integration attempts a silent SSO refresh on startup using stored B2C cookies. If the cookies have expired, a re-authentication notification will appear. Sensors will show their last known values until the session is refreshed.
