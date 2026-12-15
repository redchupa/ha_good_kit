# Good Tools Kit

[한국어](README.md) | [English](README.en.md)

[![HACS Validate](https://github.com/redchupa/ha_good_kit/actions/workflows/hacs.yml/badge.svg)](https://github.com/redchupa/ha_good_kit/actions/workflows/hacs.yml)
[![Hassfest](https://github.com/redchupa/ha_good_kit/actions/workflows/hassfest.yml/badge.svg)](https://github.com/redchupa/ha_good_kit/actions/workflows/hassfest.yml)
[![Tests](https://github.com/redchupa/ha_good_kit/actions/workflows/test.yml/badge.svg)](https://github.com/redchupa/ha_good_kit/actions/workflows/test.yml)
[![Release](https://img.shields.io/github/v/release/redchupa/ha_good_kit?label=release)](https://github.com/redchupa/ha_good_kit/releases)
[![License](https://img.shields.io/github/license/redchupa/ha_good_kit)](LICENSE)

A Home Assistant HACS integration providing 50+ everyday utilities (PDF, image, checksum, AES-GCM crypto, JSON/YAML/CSV, cron, regex, shared clipboard, RSS reader, DNS/SSL inspector, Wake-on-LAN, entity search) directly inside the Home Assistant sidebar with no Docker add-on required.

The original `ha_good_tools` Express backend has been ported to pure async Python (`aiohttp`) running natively inside Home Assistant.

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=redchupa&repository=ha_good_kit&category=integration)

## Features

- 50+ client-side and server-assisted tools in one self-contained sidebar panel with zero external CDN dependencies.
- Family shared clipboard (up to 20 pinned and 50 regular notes, optimistic revision conflict detection), saved RSS feeds, and synced preferences/favorites.
- Native Home Assistant entity search, optional admin-only Jinja template evaluation, and optional mobile push notification sharing.
- Registers native `sensor` entities for shared clipboard count and saved RSS feeds.
- Supports 15 themes and 10 languages.

## Installation

1. Add `https://github.com/redchupa/ha_good_kit` (Integration) in HACS and download it.
2. Restart Home Assistant.
3. Go to Settings -> Devices & Services -> Add Integration and search for `Good Tools Kit`.
4. Adjust network, LAN (admin-only), template evaluation (admin-only), and the memo notify target as needed. The notify target is picked from a dropdown of the notify services and notify entities that exist in your Home Assistant (leave empty to disable).

For a manual install, unpack `ha_good_kit.zip` from the [releases](https://github.com/redchupa/ha_good_kit/releases) into `config/custom_components/ha_good_kit/`. The repository source does not contain the built panel files.

## Frontend source and build

The full source of the sidebar panel (TypeScript, React) lives in [`frontend/`](frontend) under the same AGPL-3.0 license as the integration. The build output (`assets/`, `index.html` and `pdfjs-*/` in `custom_components/ha_good_kit/frontend/`) is not committed. The [release workflow](.github/workflows/release.yml) builds it from source for every tag and ships it as `ha_good_kit.zip`.

```bash
cd frontend
npm ci
npm test
npm run build   # writes to custom_components/ha_good_kit/frontend/
```

`ha-bridge.js` and `js/panel.js` are hand-written and are not built. The panel loads no external script or CDN resource at runtime. The Korean postcode lookup only links to the official search sites, which open in a new tab.

## Security and Rate Limiting

- Every outbound HTTP request validates DNS on every redirect hop and pins the connection to the validated public IP address, blocking private, loopback, link-local, CGNAT, and cloud metadata addresses.
- LAN tools (Wake-on-LAN, TCP port check) and Jinja template evaluation are enabled by default on new installs, can be turned off in the options, and only Home Assistant admins can run them. The Supervisor subnet (`172.30.32.0/23`) is always blocked.
- Outbound pacing enforces per-host spacing (10s), concurrency caps, a 30 req/min budget, a 2 MiB response limit, and automatic >= 60s cooldown on HTTP 429/503 responses.
- Storage files use per-file async locks, atomic `0600` writes, and automatic corrupt-file quarantine.

## Issues and License

- Bug reports and questions: <https://github.com/redchupa/ha_good_kit/issues>
- License: AGPL-3.0 — [LICENSE](LICENSE)

---

## ☕ Support

If this integration is helpful, consider buying me a coffee ☕
Your support helps keep the project maintained and improved.

<table>
  <tr>
    <td align="center">
      <b>Toss</b><br/>
      <img src="https://raw.githubusercontent.com/redchupa/ha_good_kit/main/images/toss-donation.png" alt="Toss Donation QR" width="200"/>
    </td>
    <td align="center">
      <b>PayPal</b><br/>
      <img src="https://raw.githubusercontent.com/redchupa/ha_good_kit/main/images/paypal-donation.png" alt="PayPal Donation QR" width="200"/>
    </td>
  </tr>
</table>

<p align="center">
  <a href="https://github.com/sponsors/redchupa"><img src="https://img.shields.io/badge/GitHub_Sponsors-❤️-pink?style=for-the-badge&logo=githubsponsors" alt="GitHub Sponsors"></a>
  <a href="https://www.paypal.com/redchupa"><img src="https://img.shields.io/badge/PayPal-Donate-00457C?style=for-the-badge&logo=paypal&logoColor=white" alt="PayPal"></a>
</p>

If you found this useful, please consider giving the repository a ⭐ Star.

<!-- ai-policy:start -->
## 🛡️ AI use and server protection

There are rules for collecting, training on or rewriting this code with AI tools, including keeping any **server-protection logic** (request pacing, delays, cooldowns).
Removing, bypassing or shortening it is not allowed, even when copying only part of the code or rewriting it with AI tools.
AI coding tools and agents must follow [AGENTS.md](AGENTS.md). See [LICENSE](LICENSE) (AGPL-3.0: modified or network-hosted versions must publish their full source).
<!-- ai-policy:end -->
