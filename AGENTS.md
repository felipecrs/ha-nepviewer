# ha-nepviewer

A Home Assistant custom integration (domain `nepviewer`). Follow Home Assistant Core's code style and conventions.

## Keep docs durable

README.md, AGENTS.md and code comments describe how things are and how to work, not how they got there. Leave out history (where code came from, what changed when), pending work, and values that already live in a file, such as version numbers and the minimum Home Assistant version in `hacs.json`. Those belong in commit messages, pull requests and release notes.

## Upstream fixes to aionepviewer

[aionepviewer](https://github.com/felipecrs/aionepviewer) is the API client. When a fix or improvement belongs in the client (requests, paging, parsing, errors, models, new endpoints), make it there instead of working around it here:

1. Open a pull request against aionepviewer.
2. Once it's released, bump the `aionepviewer==` pin in `custom_components/nepviewer/manifest.json` and `pyproject.toml`, and use the new API here.

If the integration can't wait for that release, keep the workaround small and mark it with a `TODO` that links the aionepviewer pull request and says what has to happen before it can be removed.

## Checks

Before committing, run the checks in the Development section of README.md.
