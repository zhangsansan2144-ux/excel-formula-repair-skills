# Historical implementation archive

These files document how the original macOS study was executed and scored. They are included for inspection, not presented as a portable command that can start a new full experiment.

`efficient_study.py`, `efficient_runner.py` and `efficient_model_client.py` were frozen before inference. `resume_efficient_grading.py` is the uniformly applied post-inference wrapper correction. The other scripts document the original analysis. The original machine's private runtime path in the runner is replaced by `<LOCAL_RUNTIME>`; original and public hashes are recorded in `provenance.json`. The original guard hashes in the experiment manifest are intentionally not rewritten to claim that the redacted archive is byte-identical.

The files depend on the original project layout, guard records, tool isolation, runtime, client binary and acquired benchmark. These dependencies are not reconstructed by copying this folder alone. Use `../scripts/reproduce.py` to replay statistics from the public evidence, and follow `../docs/REPRODUCING.md` for the limits of regrading and new inference.

The input-only common task prompt is included as an example. It contains no reference workbook or grading coordinates.
