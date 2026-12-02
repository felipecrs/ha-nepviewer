# ha-nepviewer

A Home Assistant custom integration (domain `nepviewer`), ported from Home Assistant Core and installed through the Home Assistant Marketplace. Keep the code in Core's style.

## Upstream fixes to aionepviewer

[aionepviewer](https://github.com/felipecrs/aionepviewer) is the API client, and it has the same maintainer as this repository. Whenever a fix or improvement belongs in the client (requests, paging, parsing, errors, models, new endpoints), make it there instead of working around it here:

1. Open a pull request against aionepviewer.
2. Once it's merged and released, bump the `aionepviewer==` pin in both `custom_components/nepviewer/manifest.json` and `pyproject.toml`, then use the new API here.

If the integration can't wait for that release, keep the workaround small and mark it with a `TODO` that links the aionepviewer pull request and says what has to happen before it can be removed.

## Checks

Run these before committing (the devcontainer has everything set up):

```sh
uv run pytest
uv run ruff check
uv run ruff format --check
uv run mypy
docker run --rm -v "$PWD":/github/workspace ghcr.io/home-assistant/hassfest
```
