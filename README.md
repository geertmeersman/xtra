<img src="https://github.com/geertmeersman/xtra/raw/main/custom_components/xtra/brand/logo.png"
     alt="Xtra Logo"
     align="right"
     style="width: 200px; margin-right: 10px;" />

# Xtra (Colruyt Group) for Home Assistant

A Home Assistant integration to monitor your **Xtra** loyalty card (Colruyt Group).

---

[![Maintainer](https://img.shields.io/badge/maintainer-Geert%20Meersman-green?style=for-the-badge&logo=github)](https://github.com/geertmeersman)
[![Buy me an Omer](https://img.shields.io/badge/Buy%20me%20an%20Omer-donate-yellow?style=for-the-badge&logo=buymeacoffee)](https://www.buymeacoffee.com/geertmeersman)

[![MIT License](https://img.shields.io/github/license/geertmeersman/xtra?style=flat-square)](https://github.com/geertmeersman/xtra/blob/master/LICENSE)
[![HACS Default](https://img.shields.io/badge/HACS-Default-41BDF5.svg?style=flat-square)](https://github.com/hacs/integration)

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg?style=flat-square)](https://my.home-assistant.io/redirect/hacs_repository/?owner=geertmeersman&repository=xtra&category=integration)

[![GitHub Issues](https://img.shields.io/github/issues/geertmeersman/xtra)](https://github.com/geertmeersman/xtra/issues)
[![Resolve Time](http://isitmaintained.com/badge/resolution/geertmeersman/xtra.svg)](http://isitmaintained.com/project/geertmeersman/xtra)
[![Open Issues](http://isitmaintained.com/badge/open/geertmeersman/xtra.svg)](http://isitmaintained.com/project/geertmeersman/xtra)
[![PRs Welcome](https://img.shields.io/badge/PRs-Welcome-brightgreen.svg)](https://github.com/geertmeersman/xtra/pulls)

[![Validation Status](https://github.com/geertmeersman/xtra/actions/workflows/validate.yml/badge.svg)](https://github.com/geertmeersman/xtra/actions/workflows/validate.yml)
[![Python](https://img.shields.io/badge/Python-FFD43B?logo=python)](https://github.com/geertmeersman/xtra/search?l=python)
[![Latest Release](https://img.shields.io/github/v/release/geertmeersman/xtra?logo=github)](https://github.com/geertmeersman/xtra/releases)
[![Downloads (latest release)](https://img.shields.io/github/downloads/geertmeersman/xtra/latest/total)](https://github.com/geertmeersman/xtra/releases/latest)
[![Last Commit](https://img.shields.io/github/last-commit/geertmeersman/xtra)](https://github.com/geertmeersman/xtra/commits)

---

## Table of contents

- [Xtra (Colruyt Group) for Home Assistant](#xtra-colruyt-group-for-home-assistant)
  - [Features](#features)
  - [Sensors](#sensors)
  - [Lovelace card](#lovelace-card)
  - [Installation](#installation)
    - [Using HACS (recommended)](#using-hacs-recommended)
    - [Manual](#manual-installation)
  - [Authentication](#authentication)
  - [Contributions](#contributions)
  - [Troubleshooting](#troubleshooting)
  - [Disclaimer](#disclaimer)

## Features

- 👤 Profile info (name, address, phone, date of birth)
- 🧾 Receipt count & last receipt details (shop, date, amount, discount)
- 🎁 Gift card count & total balance with per-card details (valid until, days remaining)
- 🃏 Built-in Lovelace card (auto-registered, nl/en/fr)
- 🔄 Automatic session refresh via silent B2C SSO flow
- 🔐 Re-authentication flow when session expires

## Sensors

| Sensor | Description | Attributes |
|--------|-------------|------------|
| `profile` | cbhId (loyalty card number) | `first_name`, `last_name`, `date_of_birth`, `gender`, `phone`, `address`, `eco_id`, `language` |
| `receipt_count` | Total number of receipts | — |
| `last_receipt_amount` | Last receipt total amount (€) | `shop`, `date`, `discount`, `receipt_id` |
| `last_receipt_discount` | Last receipt discount (€) | — |
| `gift_cards` | Number of active gift cards | — |
| `gift_card_balance` | Total gift card balance (€) | `cards` (list with `name`, `available_budget`, `original_budget`, `valid_until`, `days_until_expiration`) |

## Lovelace card

The integration includes a built-in Lovelace card (`custom:xtra-card`) that is automatically registered as a resource on setup.

Add it to your dashboard via the card editor and select `Custom: Xtra Card`, or add it manually in YAML:

```yaml
type: custom:xtra-card
```

The card shows:
- Profile header with Xtra logo, name and card number
- Chips with receipt count, gift card count and total balance
- Last receipt details (shop, date, amount, discount)
- Gift cards list with balance, validity and days remaining (highlighted in red when < 30 days)

Supports **nl**, **en** and **fr** based on your Home Assistant language setting.

## Installation

### Using HACS (recommended)

**Click on this button:**

[![Open your Home Assistant instance and open the repository inside the Home Assistant Marketplace.](https://my.home-assistant.io/badges/hacs_repository.svg?style=flat-square)](https://my.home-assistant.io/redirect/hacs_repository/?owner=geertmeersman&repository=xtra&category=integration)

**or follow these steps:**

1. Search for `Xtra` in HACS and install it.
2. Restart Home Assistant.
3. Go to **Settings > Devices & Services > Integrations** and add `Xtra`.

### Manual Installation

1. Copy the `custom_components/xtra` directory to `config/custom_components/xtra`.
2. Restart Home Assistant.
3. Follow steps 3 and 4 from the HACS installation.

## Authentication

Xtra uses **Azure B2C** with MFA (SMS) for authentication. The integration uses the website session flow (BFF + profiel.mijnxtra.be).

### How it works

```
Login form (username + password)
        │
        ▼
  Azure B2C (b2c_1a_signin)
  SMS verification code
        │
        ▼
  BFF callback → __session--bff
  Profiel callback → __session
        │
        ▼
  Step-up auth (b2c_1a_stepup_hinted)
  → unlocks data routes
        │
        ▼
  Silent SSO refresh on restart
  (B2C SSO cookies → new __session)
```

### Initial setup

1. Go to **Settings > Devices & Services > Integrations** and add `Xtra`.
2. Enter your Xtra account email and password.
3. Enter the SMS code sent to your linked phone number.

### Session lifecycle

| What | Lifetime | How renewed |
|------|----------|-------------|
| `__session` | ~1 hour | Automatically via silent B2C SSO flow |
| `__session--bff` | ~1 hour | Automatically via silent B2C SSO flow |
| B2C SSO cookies | Days/weeks | Persisted in config entry |
| Full re-auth | When SSO expires | Re-authentication notification in HA |

### SMS rate limiting

Azure B2C limits SMS requests. If you see a rate limit error, wait a few minutes before trying again.

---

## Contributions

Contributions are welcome! Please read the [Contribution Guidelines](CONTRIBUTING.md) before submitting a PR.

---

## Troubleshooting

→ Full troubleshooting guide: [docs/troubleshooting.md](docs/troubleshooting.md)

---

## Disclaimer

🚨 This project is not affiliated with Colruyt Group or Xtra. It was developed by analyzing the Xtra web application. Use at your own risk.
