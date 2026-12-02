# ha-nepviewer

A Home Assistant custom integration (domain `nepviewer`), held to the same standards as an integration in Home Assistant Core.

## Conventions

Follow the Home Assistant developer docs, and prefer what they recommend now over older patterns, even ones already in this code:

- [Code style](https://contributors.home-assistant.io/core/development/style/), [type hints](https://contributors.home-assistant.io/core/development/typing/) and [writing tests](https://contributors.home-assistant.io/core/development/tests/)
- The [integration quality scale rules](https://contributors.home-assistant.io/core/quality-scale/rules/), as best practices: custom integrations have no tier
- [Publishing a custom integration](https://contributors.home-assistant.io/marketplace/guides/integrations/) in the Marketplace
- The [integration page structure](https://contributors.home-assistant.io/writing/reference/integration-page/) and the [documentation style guide](https://contributors.home-assistant.io/writing/reference/style/), for README.md
- The [developer blog](https://contributors.home-assistant.io/blog/), for new APIs and deprecations

## Keep docs durable

README.md, AGENTS.md and code comments describe how things are and how to work, not how they got there. Leave out history (where code came from, what changed when), pending work, and versions that already live in a file, such as dependency pins and the minimum Home Assistant version in `hacs.json`. Those belong in commit messages, pull requests and release notes. Behavior users rely on, such as the polling interval and limits, stays in README.md.

## Upstream fixes to aionepviewer

[aionepviewer](https://github.com/felipecrs/aionepviewer) is the API client. When a fix or improvement belongs in the client (requests, paging, parsing, errors, models, new endpoints), make it there instead of working around it here:

1. Open a pull request against aionepviewer.
2. Once it's released, bump the `aionepviewer==` pin in `custom_components/nepviewer/manifest.json` and `pyproject.toml`, run `uv lock` (CI fails on a stale `uv.lock`), and use the new API here.

If the integration can't wait for that release, keep the workaround small and mark it with a `TODO` that links the aionepviewer pull request and says what has to happen before it can be removed.

## Checks

Before committing, run the checks in the Development section of README.md.
