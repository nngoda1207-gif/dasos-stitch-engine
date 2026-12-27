# Browser end-to-end tests

These drive the browser preview (`webapp/server.py`) with headless Chromium.

    python webapp/server.py --port 8765 &          # or any port
    cd tests/e2e && npm install
    DASOS_BASE_URL=http://127.0.0.1:8765/ npm test

Screenshots are written to `tests/e2e/artifacts/`. The tests exit non-zero on failure.
Chromium comes from `@sparticuz/chromium` (test tooling only, never shipped).
