# 2026, counted

One page recording my 2026 in public: the systems I shipped with the numbers that prove them, the fixes that landed in other people's repositories, the ones still open, and the parts that did not work.

Live at https://ghon4.github.io/2026-archive/

## What is here

- `index.html` — the page. One file, no build step, no framework.
- `styles.css` — its stylesheet. Dark by default, with a light theme behind the toggle.
- `photos/` — the two screenshots used as evidence on the page.
- `scripts/check.py` — verifies that every local reference in the page resolves and that every outbound link is https.
- `.github/workflows/` — one workflow checks the page on every push, one publishes it to GitHub Pages.

## Run it locally

```
python3 -m http.server 8000
```

Then open http://localhost:8000. Opening `index.html` directly in a browser also works.

To run the check:

```
python3 scripts/check.py
```

## Where the numbers come from

Every figure was read on 30 December 2026 from the GitHub API (commits, merged pull requests, repositories), the pub.dev API (packages and versions), the dev.to API (posts), and the projects' own READMEs (test counts and eval results). Where a number could not be checked against the code, it is not on the page.

The one-line summary under each project is written by Gemini (`gemini-3.8-flash`) from that project's own README, and is labelled as generated on the page. Those lines carry no figures.

## License

MIT. See [LICENSE](LICENSE).
