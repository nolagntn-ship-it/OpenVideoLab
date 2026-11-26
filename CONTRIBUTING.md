# Contributing to OpenVideoLab

Thank you for your interest in OpenVideoLab. The project is in its foundation
phase, so the most valuable contributions right now are design feedback,
documentation improvements and well-scoped issues.

By participating you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Before you start

- Read [docs/PROJECT_BRIEF.md](docs/PROJECT_BRIEF.md),
  [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and
  [docs/ROADMAP.md](docs/ROADMAP.md).
- Development happens in **phases**. Work that belongs to a later phase should
  be proposed as an issue rather than submitted as code.
- For anything beyond a small fix, open an issue first to agree on scope.
  Architectural changes require explicit maintainer approval.

## Development setup

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Workflow

1. Fork the repository and create a branch from `main`
   (`feat/<topic>`, `fix/<topic>`, `docs/<topic>`, `chore/<topic>`).
2. Make focused, incremental changes.
3. Run the checks locally:

   ```bash
   ruff check .
   ruff format --check .
   pytest
   ```

4. Update documentation and `CHANGELOG.md` (under *Unreleased*) when behavior
   or interfaces change.
5. Open a pull request describing **what** changed, **why**, and **how it was
   verified**.

## Commit messages

Use [Conventional Commits](https://www.conventionalcommits.org/):
`feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `chore:`, `ci:`.

## Engineering rules

- Code, comments and documentation are written in English.
- Keep the core package free of heavy dependencies (PyTorch, CUDA, ComfyUI,
  model weights) and of provider-specific APIs.
- Do not present planned features as implemented.
- Do not add performance numbers without a reproducible benchmark (hardware,
  software versions, workflow, settings and raw results).
- New functionality must come with tests. GPU-only tests must be marked
  `@pytest.mark.gpu`.
- Never commit secrets, tokens, model weights, generated videos or datasets.
- Respect third-party licenses: any new dependency, custom node or model must
  have its license identified and documented.
- Do not contribute mechanisms that bypass cloud provider quotas, session
  limits, network restrictions or terms of service.

## Licensing of contributions

OpenVideoLab is licensed under the [Apache License 2.0](LICENSE). Per Section 5
of the license, unless you explicitly state otherwise, any contribution you
intentionally submit for inclusion is licensed under the same terms. Only
submit work you have the right to license this way.
