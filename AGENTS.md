# AGENTS.md

Guidelines for AI agents (and contributors) working in this repository.

## Workflow

- **Never commit or push directly to `main`.** All changes go through a feature
  branch and a pull request.
- Create a descriptive branch off `main`, e.g. `feat/<short-description>` or
  `fix/<short-description>`.
- After opening a PR, `main` is only updated by merging the PR. Do not force
  push to shared branches.

## Privacy: never disclose the author's network

This is a public repository. **Never give away the author's IP ranges** or any
other detail of the author's own network.

- Do not put the author's real IPv4/IPv6 addresses, subnets, delegated
  prefixes, gateway addresses, hostnames, domain names, VLAN names/IDs or
  MAC addresses anywhere in the repo: code, tests, fixtures, examples, docs,
  `CHANGELOG.md`, commit messages, branch names, PR titles/descriptions or
  issue comments.
- This applies even when the values come from a real field test or a bug
  report. Describe the result generically ("tested against a router on two
  VLANs"), never with the actual addresses.
- Use reserved documentation ranges for every example and test value:
  - IPv4: `192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24` (RFC 5737)
  - IPv6: `2001:db8::/32` (RFC 3849)
  - Domains: `example.com`, `example.net`, `example.org` (RFC 2606)
- Before every commit, check the diff for addresses and hostnames that are
  not documentation values, and replace them.

## Before every change

1. Pull latest `main` and branch off it.
2. Make your change and record user-facing changes under `## [Unreleased]` in
   `CHANGELOG.md` (Keep a Changelog format: `Added`, `Changed`, `Fixed`, etc.).
3. Run lint and tests (see below). All must pass.
4. Commit with a conventional-commit message (`feat:`, `fix:`, `docs:`, `ci:`,
   `chore:`, etc.).
5. Push the branch and open a PR. The CI/CD workflow runs the same checks on
   the PR.

## Verification commands

Run these locally before pushing (these checks are also enforced locally by git hooks in `.githooks/`):

```bash
uv sync                          # install dev dependencies
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest
```

Enable the git hooks (pre-commit and commit-msg) with:
```bash
git config core.hooksPath .githooks
# or via make:
make hooks
```

## Code quality

- **Typing is required.** Add type annotations to all function and method
  signatures (`mypy` runs with `disallow_untyped_defs = true`). Use precise
  types where they add clarity (e.g. `Optional`, `List[...]`), and `--cast`/
  `Any` sparingly. Tests live in `src/test/` ("pytest is code") and are fully
  type-checked: always run `uv run mypy src` to ensure both application code
  and test functions/fixtures satisfy type checks.
- **Use named (keyword) arguments** when calling functions, especially for
  non-obvious parameters, so calls stay readable.
- **Every code path must be covered by a meaningful test.** `pytest` runs with
  `--cov-fail-under=100`; coverage is reported in the README. Write honest
  tests that exercise real behavior (loopback sockets, real config files) and
  mock only system boundaries. Do not add synthetic targets just to inflate
  coverage.

## Dependency changes

- Use `uv` for dependency management. When adding/updating dependencies, run
  `uv lock` and commit the updated `uv.lock`.
- Python version is pinned in `pyproject.toml` (`requires-python`); keep the
  tool config (`ruff`, `mypy`) in sync.

## Releases

- Releases are cut from `main` only.
- Bump the version in `pyproject.toml` **and** `src/vlan_probe/__init__.py`
  (`__version__`), then run `uv lock`.
- Move entries from `## [Unreleased]` into a dated `## [X.Y.Z] - YYYY-MM-DD`
  section in `CHANGELOG.md` and update the comparison links at the bottom.
- Releases are created **only by the GitHub workflow** — never create tags or
  releases from the CLI with `gh`. Publishing the distribution to PyPI is
  handled by the GitLab CI workflow (trusted publishing).