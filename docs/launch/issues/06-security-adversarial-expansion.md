## Security adversarial cases round 2

**Problem**: tests/security maps current defenses, but new mechanisms
(MRTR confirmations, permission audit log, completion cache) deserve their
own attacks.

**Scope**: Attack ideas: replayed MRTR accept across different tools
(method-binding already blocks — prove it), cache key collisions across
tool schemas, permission rule shadowing between kind- and risk-rules.

**Definition of done**: one attacking test per idea in tests/security/;
any hole fixed mechanically; red-team-v1.md table extended.

**Files**: `tests/security/`, possibly `src/byoa/{mcp,budget,security}`.
