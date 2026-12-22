# GitHub Actions references used by the Windows build

The workflow uses immutable commit SHAs rather than moving version tags. The version and SHA below were read from each official GitHub release page on 2026-11-12.

- `actions/checkout` v7.0.1 — `3d3c42e5aac5ba805825da76410c181273ba90b1` — https://github.com/actions/checkout/releases
- `actions/setup-python` v7.1.0 — `6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` — https://github.com/actions/setup-python/releases
- `actions/upload-artifact` v7.0.2 — `cf430e030ddbb5b0abf93d22962f4752f3646cd9` — https://github.com/actions/upload-artifact/releases
- GitHub's Python workflow guide recommends `setup-python` to select a consistent interpreter: https://docs.github.com/actions/guides/building-and-testing-python

The action pins were selected for the Windows-hosted workflow. Before upgrading them, review the official release notes and replace each SHA with the full SHA from the intended official release.
