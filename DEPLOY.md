# Release checklist

Use this checklist for the source checkout. The authoritative inputs are [package metadata](pyproject.toml), [the runtime version](src/arafix/__init__.py) and [the publication workflow](.github/workflows/publish.yml). A checklist entry records work to perform for a specific release.

## Before tagging

- [ ] Choose an unused version. Match `project.version` and `arafix.__version__`. Verify author, date, version and identifier in [CITATION.cff](CITATION.cff) against the release record.
- [ ] Move the relevant [Unreleased changes](CHANGELOG.md) into a versioned heading. Check older headings for collisions before assigning a number.
- [ ] Install development extras in a fresh environment and run the checks below from the repository root.
- [ ] Review [evaluation results](docs/metrics.md) against the exact reference files. Check the text and PDF examples in [README](README.md).
- [ ] In a clean build workspace, verify the source distribution and wheel. Test the built wheel in a fresh environment outside the checkout.

```bash
python -m pip install -e ".[dev]"
python -m ruff check src tests examples
python -m mypy src
python -m pytest tests --doctest-modules src/arafix -q
python scripts/stress_test_report.py --skip-perf
python -m build
python -m twine check --strict dist/*
```

## Publication and verification

- [ ] Follow [RELEASING.md](RELEASING.md) for TestPyPI, PyPI and Pages. The three targets have distinct workflows or environments.
- [ ] Verify `python -m arafix --version` and `python -m arafix text "ﺎﺒﺣﺮﻣ"` in the clean installation. Check that the latter returns `مرحبا`.
- [ ] Confirm the chosen version, its files and the release notes after publication.
- [ ] If updating the browser demo, verify the wheel name and bytes separately. A PyPI release alone does not replace `docs/wheels/`.
