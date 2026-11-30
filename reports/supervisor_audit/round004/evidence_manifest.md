# AIOS Round 004 Evidence Manifest

| Criterion | Evidence ID | File Path | SHA-256 |
|---|---|---|---|
| AC-01 | `EV-CE20401D` | `reports/supervisor_audit/round004/ac01_clean_venv_cli.log` | `c38a59d1a681540b130da0e23e5b839c0a0df40b73cc9c5bb6f92eb9d872b10c` |
| AC-02 | `EV-8953B46C` | `reports/supervisor_audit/round004/ac02_protocol_decision_integrity.log` | `eb1d0b15c38bf5d6083187b906ffbce30a9c21c04783f5d80239e97c4dafc42b` |
| AC-03 | `EV-BD9970CF` | `reports/supervisor_audit/round004/ac03_atomic_transaction_rollback.log` | `3452bdc60cc15f50c9d23e748e30fc88c807a70e3c406ea22b10eeae69442d9c` |
| AC-04 | `EV-EDB20BA2` | `reports/supervisor_audit/round004/ac04_completion_gate_evidence_integrity.log` | `dd5fc4177389edcc040cadcca8dcf57a6ec8cace47cd43284e7b8d28bd94464f` |
| AC-05 | `EV-33FB8BB4` | `reports/supervisor_audit/round004/ac05_manual_bridge_provenance.log` | `39fd9536dfe26e65aefcc05d6a4950829880da33d6b5adf5f967f5fe9588a6d5` |
| AC-06 | `EV-63D45770` | `reports/supervisor_audit/round004/ac06_docs_check.log` | `16b45b227d2ad887c0cfb98d9d9903a141d83d6421318b1495acffc0b501ebc9` |
| Supporting (All) | `EV-04258D5C` | `reports/supervisor_audit/round004/pytest_full_round4.log` | `03846a89df8e17293b50577d7542248f558e29f87ee7c4fdbdd7c0b0f1ffc542` |
| Supporting (Consistency) | `EV-EED09CF2` | `reports/supervisor_audit/round004/verify_final_round4.log` | `8c7afdedb4d7350b884ed8a80d785acf887af3ba9720ea70828e58c643906c2a` |

## Provenance Note on Round 003 `verify.log`
- In Round 003, `reports/supervisor_audit/round003/verify.log` was registered as `EV-A9B84D6E` before `handoff REP-AUDIT-003`, and then overwritten post-handoff with updated counts (`reports=3, evidence=8`), which triggered `INTEGRITY_MISMATCH` on `EV-A9B84D6E`.
- In Round 004, **zero** existing evidence files were overwritten. Every log was finalized before `evidence add` and `verify_final_round4.log` was saved as a separate file.
