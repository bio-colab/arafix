# FLAW regression fixtures

[manifest.json](manifest.json) contains the inputs and expectations for six cases. Run `python -m pytest tests/test_flaws_regression.py` from the repository root.

| ID | Phase |
|----|-------|
| FLAW_01 | C (page ranges) |
| FLAW_02 | B (lexicon) |
| FLAW_03 | C (currency LTR) |
| FLAW_04 | D (hybrid mojibake) |
| FLAW_07 | B (PF tatweel) |
| FLAW_08 | C (terminal punct) |

