# Upstream revision candidates for M5 review

These are exact parent and fix pairs from Black history. Each fix changes production Python and adds or changes regression tests or fixtures. The table records test provenance. Full-suite outcomes and fault labels are pending execution and M5 review.

| Fix | Base SHA | Head SHA | Production paths | Upstream regression evidence |
| --- | --- | --- | --- | --- |
| Preserve whitespace in doctest docstrings | `8f4a058eeb2c664ef1cc2847d3882fc4a82fe3fa` | `0aa7ce6926f097d06e348edf89937d3f770b37f1` | `src/black/strings.py` | Four new doctest fixtures and changes to `tests/test_black.py`. [Black PR 5687](https://github.com/psf/black/pull/5687). |
| Keep walrus parentheses for older Python targets | `ca3def85254274624c2e3909c9e36f832bb0cd05` | `e6928088181fb55872fa9013383a4834002c20bf` | `src/black/__init__.py`, `src/black/linegen.py`, `src/black/mode.py` | New fixture cases for Python 3.8 and 3.10. [Black PR 5619](https://github.com/psf/black/pull/5619). |
| Keep parens around comparison operands with string trailers | `a2673740565ec4c29a265c74ea93a2e6da2db79b` | `4799e3405c070545855722647cbc965eb527b41e` | `src/black/trans.py` | Changed `preview_long_strings__regression.py` fixture. [Black PR 5666](https://github.com/psf/black/pull/5666). |
| Format an unchanged notebook cell once | `4724f13b7c6e246fc015d809f14b3de605819496` | `cf3e0938971fc5cd0d71e7b696e86a6fb953332a` | `src/black/__init__.py` | Changed notebook tests in `tests/test_ipynb.py`. [Black PR 5683](https://github.com/psf/black/pull/5683). |
| Preserve separate type-ignore comments when removing parentheses | `57482969ff77a50188f7e29030bf5da37bcb6c5a` | `0b5c7a41467e4090a366afc4c2bae701e6ede31e` | `src/black/lines.py` | New `type_ignore_parenthesized_expression.py` fixture. [Black PR 5686](https://github.com/psf/black/pull/5686). |

A candidate may introduce a test absent from its parent. Record both exact untouched inventories. If M5 approves a common-head-test oracle, document the test-only overlay on the base and label failures using repeated base-with-oracle and fixed-head results. Record new or changed tests separately in the selector inputs. Preserve the path rule already frozen in the mapping audit.
