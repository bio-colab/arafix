# Contributing

Thanks for caring about Arabic text integrity.

## Highest-value contributions (in order)

1. **PDFs that break us** — with a short note of expected vs actual text  
2. **Layout edge cases** — multi-column, tables, headers  
3. **New extractors** — implement `Extractor` + `@register`  
4. **Stronger order signals** — pure functions in `diagnose.py`  
5. **Docs** — English or Arabic clarifications  

## Dev setup

```bash
pip install -e ".[dev]"
python -m pytest tests --doctest-modules src/arafix -q
python -m ruff check src tests examples
python -m mypy src
```

## Rules of the house

- **Do not invent characters** (especially CID fonts). Prefer explicit failure.
- **Do not “fix just in case.”** Every stage needs a signal.
- Prefer a new **named test** that documents a *decision*, not a line of code.
- Core stays **dependency-free**. Optional extras only.

## PR tips

- Keep diffs focused.
- Add CHANGELOG notes under `Unreleased` if you touch user-visible behavior.
- Run the suite before pushing.

## Documentation and benchmarks

Run [the examples](docs/usage.md) against the checkout with both PDF engines installed. Include the engine, settings, reference file, edit counts and denominators when updating [the metrics](docs/metrics.md). Keep experimental results separate from regression thresholds. The browser playground uses PDF.js and a separately packaged Python wheel.

License: MIT (see [LICENSE](LICENSE)).
