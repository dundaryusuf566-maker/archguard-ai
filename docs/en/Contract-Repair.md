# Restoring required fields

Turkish original: [examples/repair-guide.md](../../examples/repair-guide.md)

Run the preview first, in the project root:

```powershell
python repair.py examples/published.json examples/proposed.json
```

The first file is the trusted published contract, the second the proposal to edit. For a real PR, put the common ancestor's version of the same contract in a separate file and use your own working copy as the second path. The preview does not change the target. Keep the sample violation for later tests.

The engine compares the top-level required fields of the same contract. It brings back the published definition of a deleted field; if the definition is still the same, it only adds the field back to the required list. The suggestion covers every missing required field in the file. If a definition conflicts or there are complex schema constraints, it asks for a manual review. If the whole contract was deleted, check the file in Git.

Review the diff and check that the producer really sends the fields. To apply, add the `--approve` option and the code shown in the preview to the same command. The code is bound to the file contents, the target path and the result. It is a change check, not user authentication. The engine parses the temporary file again and verifies the expected field changes and required-field compatibility. On success it replaces the target in one operation. Do not edit concurrently. Use Git or a separate backup to go back.

Afterwards run the same PR analysis and the service tests again. This check does not change service code and does not guarantee run-time behaviour. If removing the field is intentional, consider a new event version.
