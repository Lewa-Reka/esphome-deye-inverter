# Recording firmware differences

## Investigating a wrong reading

1. Search open **and closed** issues and PRs for the register number, the entity name and "scaling".
2. List every report as: model, MAIN version, protocol version, correct or wrong. Mark missing versions as unknown; do not guess them.
3. Look for the boundary: the newest version that works and the oldest that does not.
4. Separate model from firmware. The same model on two versions, or two models on one version, tells them apart. A boundary seen on one model only is `reported`.
5. Compare with the protocol PDF. Measurements win over the PDF; record the conflict.
6. If the evidence does not settle it, add an open question that names the missing measurement. Do not change the package.

## Writing an entry

- One row per difference and one short sentence per cell. Link the issue instead of retelling it.
- State the current truth and correct a row in place. History stays in git and in the linked issues.
- Use the statuses from `README.md`.
- Move an open question to Differences once it is settled.
- A package change and its row belong in the same PR.
- General project changes go to GitHub Releases, not here.
