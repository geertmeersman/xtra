"""Constants for the Xtra (Colruyt Group) integration."""

DOMAIN = "xtra"

# Azure B2C
B2C_TENANT_DOMAIN = "dcsxtraprod.onmicrosoft.com"
B2C_POLICY_SIGNIN = "b2c_1a_signin"
B2C_RESOURCE_ID = "c56f8b53-33a9-45a2-b468-b21bfde1d64f"

# App client (mobile app) - public client, no secret needed
B2C_APP_CLIENT_ID = "55ac5d45-f1b7-4a78-853a-abe6dbb97505"
B2C_APP_REDIRECT_URI = "xtradcsauth://oauth/redirect"

# BFF client (website backend) - used for website session
B2C_BFF_CLIENT_ID = "406d6782-af2f-4eb4-8390-996719ff174d"
B2C_BFF_REDIRECT_URI = "https://bff.mijnxtra.be/callback"

B2C_SCOPE_APP = (
    f"openid profile offline_access"
    f" https://{B2C_TENANT_DOMAIN}/{B2C_RESOURCE_ID}/registered"
    f" https://{B2C_TENANT_DOMAIN}/{B2C_RESOURCE_ID}/bees.userprofile.user"
    f" https://{B2C_TENANT_DOMAIN}/{B2C_RESOURCE_ID}/up-userconsent.full"
    f" https://{B2C_TENANT_DOMAIN}/{B2C_RESOURCE_ID}/up-subscriptions.write"
    f" https://{B2C_TENANT_DOMAIN}/{B2C_RESOURCE_ID}/up-gdpr.write"
    f" https://{B2C_TENANT_DOMAIN}/{B2C_RESOURCE_ID}/up-user.write.alldata"
)

B2C_AUTHORIZE_URL = f"https://login.myxtra.be/{B2C_TENANT_DOMAIN}/{B2C_POLICY_SIGNIN}/oauth2/v2.0/authorize"
B2C_TOKEN_URL = (
    f"https://login.myxtra.be/{B2C_TENANT_DOMAIN}/{B2C_POLICY_SIGNIN}/oauth2/v2.0/token"
)

# Website API (Remix + BFF)
PROFIEL_BASE_URL = "https://profiel.mijnxtra.be"
BFF_BASE_URL = "https://bff.mijnxtra.be"

# Remix data routes
ROUTE_ROOT = "root"
ROUTE_RECEIPTS = "routes/receipts+/_layout/index"
ROUTE_GIFT_CARDS = "routes/gift-cards+/_index._layout/index"

# BFF REST endpoints
BFF_PROFILE_URL = f"{BFF_BASE_URL}/xtra/authentication/v1/user/profile"
BFF_USERCONSENT_URL = f"{BFF_BASE_URL}/xtra/authentication/v1/userconsent"

# Update interval
DEFAULT_SCAN_INTERVAL = 900  # 15 minutes

# Frontend card
CARD_FILENAME = "xtra-card.js"
CARD_URL = "/xtra/xtra-card.js"
CARD_ICON_FILENAME = "xtra-icon.png"
CARD_ICON_URL = "/xtra/xtra-icon.png"
CARD_REGISTERED = "card_registered"

# Config keys
CONF_USERNAME = "username"
CONF_PASSWORD = "password"  # nosec B105
CONF_SESSION_BFF = "session_bff"
CONF_SESSION = "session"
CONF_B2C_COOKIES = "b2c_cookies"
