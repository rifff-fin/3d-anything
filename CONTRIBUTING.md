# Contributing

Thanks for helping. A few things keep this project easy to use and easy to trust.

- **Run the tests** before a pull request: `python3 tests/run_tests.py` (add
  `--three node_modules/three` after `npm i three@0.187.0` to include the browser renders).
- **Keep the scripts light.** Python 3.9+ with Pillow and NumPy only. Anything heavier must be
  optional, like `rembg` and Playwright are now.
- **Show it.** For visual changes, attach before/after renders from `shoot.py`.
- **Be honest about limits.** This rebuilds a shape from one photo. Changes that make it
  look like a scan when it isn't one won't be merged.
- **Sample images** in `tests/samples` are drawn in code by `tests/make_samples.py`. Please
  don't add photos you don't own.

Ideas and bug reports are welcome as issues. Photos that break the mode picker are especially
useful (with permission to share them).
