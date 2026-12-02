# ha-nepviewer

A Home Assistant custom integration (domain `nepviewer`), held to the same standards as an integration in Home Assistant Core.

## Conventions

Follow the Home Assistant developer docs, and prefer what they recommend now over older patterns, even ones already in this code:

- [Code style](https://contributors.home-assistant.io/core/development/style/), [type hints](https://contributors.home-assistant.io/core/development/typing/) and [writing tests](https://contributors.home-assistant.io/core/development/tests/)
- The [integration quality scale rules](https://contributors.home-assistant.io/core/quality-scale/rules/), as best practices: custom integrations have no tier
- [Publishing a custom integration](https://contributors.home-assistant.io/marketplace/guides/integrations/) in the Marketplace
- The [integration page structure](https://contributors.home-assistant.io/writing/reference/integration-page/) and the [documentation style guide](https://contributors.home-assistant.io/writing/reference/style/), for README.md
- The [developer blog](https://contributors.home-assistant.io/blog/), for new APIs and deprecations

## Docs

README.md is for users: the Marketplace shows it on the page of the integration. Put anything for contributors in CONTRIBUTING.md.

- Use GitHub alerts (`> [!NOTE]`, `> [!TIP]`, `> [!IMPORTANT]`, `> [!WARNING]`) and tables where they help a reader skim, even though the style guide says to avoid tables. Both GitHub and the Marketplace render them. Keep each alert to one paragraph: the Marketplace joins paragraphs and drops lists inside an alert.
- Wrap parts that only make sense on GitHub, like the logo and the install badge, in `<!-- ha-marketplace:exclude-start -->` and `<!-- ha-marketplace:exclude-end -->`.

Docs and code comments describe how things are and how to work, not how they got there. Leave out history (where code came from, what changed when), pending work, and versions that already live in a file, such as dependency pins and the minimum Home Assistant version in `hacs.json`. Those belong in commit messages, pull requests and release notes. Behavior users rely on, such as the polling interval and limits, stays in README.md.

## Upstream fixes to aionepviewer

[aionepviewer](https://github.com/felipecrs/aionepviewer) is the API client. When a fix or improvement belongs in the client (requests, paging, parsing, errors, models, new endpoints), make it there instead of working around it here:

1. Fix it in aionepviewer and release it.
2. Renovate opens a PR that bumps the `aionepviewer==` pin in `custom_components/nepviewer/manifest.json` and `pyproject.toml` and updates `uv.lock`. Use the new API in that PR by pushing new commits to its branch, and never amend Renovate's commit. Renovate then stops updating the branch, so a newer release needs a rebase from the PR's checkbox. To bump it yourself, change both pins and run `uv lock` (CI fails on a stale `uv.lock`).

## Checks

Before committing, run the checks in [CONTRIBUTING.md](CONTRIBUTING.md).
