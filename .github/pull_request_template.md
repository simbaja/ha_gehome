## Summary

<!-- Briefly describe what this PR changes and link any related issue (e.g., Fixes #123). -->

## SDK vs. Integration Boundary

<!-- Confirm ERDs/converters are in gehomesdk (link SDK PR/version if applicable) and only HA entities/quirks/integration logic live here. -->

## Checklist

- [ ] Offline tests pass locally (`.venv\Scripts\python.exe -m unittest discover -s tests`)
- [ ] Type check passes with no new errors (`pyright`)
- [ ] Changes follow [`AGENTS.md`](AGENTS.md) and [`docs/standards/`](docs/standards/)
- [ ] No credentials, passwords, or OAuth tokens are included

## Testing & AI Disclosure

- **Tested on:** <!-- e.g., Offline unit tests only / Live Home Assistant instance (appliance model #) -->
- **AI-assisted:** <!-- No / Yes (tool used; all changes reviewed and verified by author) -->
