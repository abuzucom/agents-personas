# Data sent to the model provider

Each mode has its own input set. The `tests` pull request review sends the provider two items:

- the fenced pull request content (the diff, the title, the body, and the file names)
- the persona prompt `bundles/tests-full.md`

The bundle joins `AUDIT.md` and the nine `docs/checks/T<f>.md` files. It holds no other repository data.

Every mode loads the same bundle.

## Trusted options

The caller workflow sets three options. The engine places the values in `TRUSTED_CONTEXT.options`:

- `critical_flows` lists the declared critical flows.
- `test_layout` maps path globs to the unit, integration, and e2e layers.
- `include_advisory` adds Advisory classes to the `tests` mode.

Pull request content has no path to these values.

## Hook items

A `review_hooks.py` file in this directory adds these items to `REVIEW_TARGET`:

- head tree file names and test config excerpts from the inventory
- the test-to-symbol index for each chunk
- prescan candidates

The items can quote pull request text. The items therefore stay in `REVIEW_TARGET` and out of `TRUSTED_CONTEXT`.

## Local modes

Local modes run through `engine/run_eval.py --model-call`. The triage mode sends these items:

- the failing test log
- the test file and the optional diff
- the optional base and head result files

Freeman sends the triage log unchanged. Redaction precedes the run.

## Secrets

Freeman sends no GitHub token and no other secret. The wrapper holds `MODEL_API_KEY` for the provider call alone.
