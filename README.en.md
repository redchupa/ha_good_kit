# Good Tools Kit

[한국어](README.md) | [English](README.en.md)

[![HACS Validate](https://github.com/redchupa/ha_good_kit/actions/workflows/hacs.yml/badge.svg)](https://github.com/redchupa/ha_good_kit/actions/workflows/hacs.yml)
[![Hassfest](https://github.com/redchupa/ha_good_kit/actions/workflows/hassfest.yml/badge.svg)](https://github.com/redchupa/ha_good_kit/actions/workflows/hassfest.yml)
[![Tests](https://github.com/redchupa/ha_good_kit/actions/workflows/test.yml/badge.svg)](https://github.com/redchupa/ha_good_kit/actions/workflows/test.yml)
[![Release](https://img.shields.io/github/v/release/redchupa/ha_good_kit?label=release)](https://github.com/redchupa/ha_good_kit/releases)
[![License](https://img.shields.io/github/license/redchupa/ha_good_kit)](LICENSE)

I got tired of searching for a different website every time I wanted to merge a couple of PDFs, shrink a photo, convert units or send a link from my PC to my phone. So I put all of that in one place.

Install it and you get a "Good Tools Kit" entry in the Home Assistant sidebar with more than 50 small tools inside. No add-on to install, and it works the same in the HA mobile app. Most tools that handle files run right in your browser, so your photos and documents don't get uploaded anywhere.

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=redchupa&repository=ha_good_kit&category=integration)

## What you can do with it

### Everyday stuff

- **Family shared clipboard**: copy a link on your PC and open it on your phone. Pin the things you check often, like the shopping list or the Wi-Fi password. You can also send a note to a chosen phone as a notification.
- **PDF merge / split**: combine several PDFs into one, pull out just the pages you need, or turn a stack of photos into a single PDF.
- **File converter**: turn PDF pages into JPG or PNG images, and change image formats and sizes.
- **Shrink photos / remove location data**: make a photo small enough to upload, and strip the hidden GPS location from it.
- **Unit and date calculator**: temperature, length, weight, area, plus countdowns to a date and age calculation.
- **Currency calculator**: convert between 15 currencies at once. You can type in the rates yourself.
- **Character counter**: counts characters with and without spaces as you type.
- **Barcode and QR maker / scanner**: make a Wi-Fi QR code for guests, or read a QR code from a photo.
- **Speech to text, text to speech**: talk into the mic and get the words typed out, or have written text read aloud.
- **Screen flashlight**: turns your screen into a light, with color options and an SOS blink.
- **Subtitle converter**: switch between SMI, SRT and VTT, and shift the timing when subtitles are out of sync.
- **Short link checker**: see where a bit.ly style link really goes before you click it.
- **RSS reader**: keep the blogs and news feeds you follow in one list and read them without the clutter.
- There's also a special character map, an .eml email file viewer, and a couple of tools made for Korean users (Korean keyboard typo fixer, postcode lookup).

### For Home Assistant users

- **YAML checker**: catch indentation and syntax mistakes in your config before you restart.
- **Cron simulator**: explains what something like `0 7 * * 1-5` means in plain words and shows the next 5 run times.
- **Template collection**: copy common templates with one click and test them against your own HA.
- **Ping, port check, Wake-on-LAN**: check whether your router or NAS is up, and turn on a PC remotely.
- **Entity search**: find an entity by name even when you have hundreds of them.

### For developers and web work

Format and explore JSON, beautify or minify code, compare two texts, test regex, encode and decode Base64 or URLs, read a JWT, generate UUIDs, convert timestamps, convert colors, make favicons, check when an SSL certificate expires, look up your public IP and DNS records, generate passwords, encrypt text, and check file hashes. Most of what you'd normally go searching for is in here.

### Just for fun

- **Ladder game**: decide who buys coffee today.
- **Lunch roulette**: spin a wheel with whatever menu you put in.
- **Reaction time test, lottery number picker, Magic Eye maker, GIF maker, ASCII art.**

Star the tools you use most and they show up at the top. There are 15 color themes to pick from and the interface is available in 10 languages.

## Install

1. Click the HACS button above. If that doesn't work, add `https://github.com/redchupa/ha_good_kit` in HACS as a custom repository with the type set to Integration.
2. Download it and restart Home Assistant.
3. Go to Settings → Devices & Services → Add Integration and pick `Good Tools Kit`.
4. Once Good Tools Kit shows up in the sidebar, you're done.

A few things can be changed in the options:

- Which phone gets note notifications. Pick from the notify targets your HA already has. Leave it empty to turn notifications off.
- Ping, port check, Wake-on-LAN and template testing. These are on by default and only HA admin accounts can use them. Turn them off if you don't need them.
- Tools that reach out to the internet (short link checker, RSS, SSL check, exchange rates and so on) can be turned off separately. The ones that make HA open an address you enter (short link checker, DNS lookup, HTML viewer, RSS, SSL check) are for HA admin accounts only.

To install without HACS, download `ha_good_kit.zip` from the [releases page](https://github.com/redchupa/ha_good_kit/releases) and unzip it into `config/custom_components/ha_good_kit/`. Downloading the repository source directly won't work, because the built panel files aren't in it.

Installing also adds two sensors: the number of notes in the shared clipboard and the number of saved RSS feeds. Put them on a dashboard or use them in automations if you like.

## Why it's safe to use

- File tools for PDFs, photos and subtitles run inside your browser. Your files don't leave your device.
- The panel doesn't load any outside scripts. The postcode lookup only opens the official site in a new tab.
- Tools that look up web addresses are blocked from reaching devices on your home network or your router.
- To avoid putting load on other people's servers, requests are limited: at least 10 seconds between requests to the same site, no more than 30 per minute, and a cap on how many run at once. If a server says it's busy, the tool waits at least 60 seconds before trying again.
- The shared clipboard and RSS list are stored only in your HA config folder, and saving is done so a power cut in the middle won't corrupt the file.

## Panel source code

The full source of the sidebar panel (TypeScript, React) is in the [`frontend/`](frontend) folder under the same AGPL-3.0 license as the integration. Built files are not committed. The [release workflow](.github/workflows/release.yml) builds them from source for each tag and publishes them as `ha_good_kit.zip`.

```bash
cd frontend
npm ci
npm test
npm run build   # outputs to custom_components/ha_good_kit/frontend/
```

`ha-bridge.js` and `js/panel.js` are hand-written and not part of the build.

## Questions and feedback

- Found a bug, something annoying, or have an idea for a new tool? Open an [issue](https://github.com/redchupa/ha_good_kit/issues).
- License: AGPL-3.0, see [LICENSE](LICENSE)

---

## Support

If you use this and it saves you some time, buying me a coffee really helps. It goes toward fixing things and adding new tools.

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
  <a href="https://github.com/sponsors/redchupa"><img src="https://img.shields.io/badge/GitHub_Sponsors-Sponsor-pink?style=for-the-badge&logo=githubsponsors" alt="GitHub Sponsors"></a>
  <a href="https://www.paypal.com/redchupa"><img src="https://img.shields.io/badge/PayPal-Donate-00457C?style=for-the-badge&logo=paypal&logoColor=white" alt="PayPal"></a>
</p>

If it helped, a Star on the repository is appreciated too.

<!-- ai-policy:start -->
## AI use and server protection

The license is AGPL-3.0 (see [LICENSE](LICENSE): modified or network-hosted versions must publish their full source). What follows is a request, not an extra license term.
The code has **server-protection logic** (request pacing, delays, cooldowns) that keeps load on external services low. Please keep it, also when you copy only part of the code or rewrite it with AI tools.
[AGENTS.md](AGENTS.md) spells out these requests for AI coding tools and agents.
<!-- ai-policy:end -->
