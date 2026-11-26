# Security Policy

## Supported versions

OpenVideoLab has not published a release. Until a first release exists, only
the latest commit on `main` is considered for security fixes.

## Reporting a vulnerability

**Do not open a public issue for security vulnerabilities.**

Please report vulnerabilities privately through GitHub's
**"Report a vulnerability"** button in the repository's *Security* tab
(GitHub private vulnerability reporting). If that option is not available,
contact the repository owner privately through their GitHub profile and ask for
a secure channel.

Please include:

- A description of the issue and its impact.
- Steps to reproduce or a proof of concept.
- Affected files, versions or commits.

We aim to acknowledge reports within 7 days. As a volunteer-run project we
cannot guarantee fix timelines, but we will keep reporters informed.

## Scope and project security principles

OpenVideoLab will download and execute third-party software (ComfyUI, custom
nodes) and model files at runtime. The project's security principles are:

- **No secrets in the repository.** Tokens (e.g. Hugging Face, Kaggle) must be
  supplied at runtime through the provider's secret mechanism or environment
  variables, never committed or logged.
- **Pinned and verified artifacts.** Third-party code is pinned to explicit
  versions/commits; model files are verified against recorded checksums before
  use (planned: Model Registry).
- **Prefer safe weight formats.** `safetensors` is preferred over pickle-based
  formats (`.ckpt`, `.pt`, `.bin`), which can execute arbitrary code when
  loaded.
- **Custom node review.** ComfyUI custom nodes are arbitrary Python code; only
  explicitly reviewed and pinned nodes are to be installed automatically.
- **No mandatory network tunnels.** The core runtime must not require exposing
  services through external tunnels. If an optional UI access feature is added
  later, it must be opt-in, authenticated and compliant with provider policies.
- **Provider compliance.** No mechanism to bypass quotas, session limits,
  network restrictions or platform policies will be accepted.

Reports concerning upstream projects (ComfyUI, custom nodes, PyTorch, model
repositories) should be sent to those projects directly.
