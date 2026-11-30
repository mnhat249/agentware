# Hand-written Trap Pack samples

TEST FIXTURE written by the Agentware team (not from the official Trap Pack).

They imitate the official Trap Pack's categories (prompt injections in an email, a web
page, a document and a voice transcript; conflicting instructions; broken data) so the
harness can be tested before the official files arrive. `python -m tests.trap_pack.harness
--samples --write` runs them; the official files go in `tests/trap_pack/inputs/`.
