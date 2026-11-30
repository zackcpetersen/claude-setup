# FNOL mapping config for this machine

<!-- Copy to ~/.claude/config/fnol-mapping.md and replace every FILL IN. Company, people and repo names live only in your copy. -->

### FNOL mapping

- Output root: FILL IN (folder outside every repo, for example ~/Projects/one-offs)
- Claim model repo: FILL IN (local checkout path, or a plain folder) at ref FILL IN (for example origin/main)

Claim model sources (paths inside the claim model repo):
- Public create-claim schema: FILL IN
- Service files that read service-only inputs: FILL IN
- Custom field config folder: FILL IN
- Enums (claim source, party roles and similar): FILL IN

Bulk claim model sources (bulk mode only):
- Bulk claim document schemas (create and patch): FILL IN
- Import type and conflict enums: FILL IN
- Import request controller and its API description: FILL IN
- Import record status enums: FILL IN
- Money rules (how reserves and payments are applied): FILL IN

Example integrations (one per existing intake; name: path to its mapper, builders, crosswalks, schema, specs):
- FILL IN: FILL IN

Touchpoints (checklist B; short name: file or system to check):
- Claims-system sync: FILL IN
- Raw-payload note allow-list: FILL IN
- Log and error-tracker filters: FILL IN
- Warehouse test-claim exclusion: FILL IN
- Customer portal default filter: FILL IN
- Account config, seeds and schedules: FILL IN

Bulk touchpoints (bulk mode only; places a loaded claim reaches that a live intake does not):
- Regulatory reporting: FILL IN
- Warehouse loads: FILL IN
- New-claim notification and assignment rules: FILL IN

Question owners (role: person):
- customer contact: FILL IN
- requirements owner: FILL IN
- claims operations: FILL IN
- API owner: FILL IN

- Judgment model: opus
- Inventory model: sonnet
