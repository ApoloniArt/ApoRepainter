# README badges

The badge block under the title in `README.md` uses shields.io. Nothing to install: GitHub shows the image and
shields.io reads the repository, so the badges update by themselves (shields.io caches, so changes can take
minutes to an hour).

| Badge | Source |
|---|---|
| ComfyUI Extension | fixed label |
| Version | `version` in `pyproject.toml` on `main` (never type a version by hand) |
| License | the repository's LICENSE |
| Dependencies | typed by hand: the number of entries in `dependencies` in `pyproject.toml` (`None` if zero) |
| Last Update / Activity | commit history |
| Stars / Follow | GitHub |
| Discord | fixed link |

The repository must be public with default branch `main`; while it is private, Version, License and Stars show
"repo not found". If they stay stale after going public, add `&v=2` to the end of the stale badge `src`
addresses and commit.

The centred title uses `<h1 align="center">` because Markdown cannot centre text. The default size is
`style=flat`; `style=for-the-badge` gives bigger badges. A live Discord member count needs the Discord server
widget enabled and the server ID: `https://img.shields.io/discord/<SERVER_ID>`.
