name: discover-mblab

on:
  workflow_dispatch:

jobs:
  discover:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"

      - name: Install Blender as a Python module
        run: pip install bpy

      - name: Probe human generation
        run: python tools/probe_human.py

      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: human-probe
          path: out/
          if-no-files-found: ignore
