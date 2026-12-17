# Contributing

This is a personal study project that I am sharing as it is. Corrections are welcome.

## What helps most

- **Factual errors.** AWS changes: limits, defaults, prices and service names go out of date. Open an issue
  with the page, the sentence, and a link to the AWS documentation that says otherwise.
- **Lab steps that fail.** Say which lab and step, the command you ran, and what you saw instead of the
  expected result. Remove account IDs and other identifiers from anything you paste.
- **Unclear explanations.** If a page left you guessing, say where.

## Pull requests

Small fixes are welcome as pull requests. Before you open one:

```bash
python -m pytest -q
python tools/check_lab.py NN     # for a change to lab NN: its page, stacks or tools
```

- Pages follow `docs/authoring.md`; labs follow `docs/lab-contract.md`.
- The study site stays plain HTML, CSS and JavaScript with no build step.
- `main` holds the lab starter files. Do not add lab answers to `main`; they live on `progress`.

## What does not belong here

- Questions copied from the real exam, from exam-dump sites or from commercial practice tests.
  Every quiz question must be original.
- Text copied from AWS documentation or other copyrighted material. Link to it instead.
- Real account IDs, ARNs, access keys, email addresses or other personal data, in files or in
  pasted command output. Use AWS's documentation placeholders such as `111122223333`.

## Licence

By contributing you agree that your contribution is licensed as the rest of the repository is:
MIT for code, CC BY 4.0 for course content (see `LICENSE` and `LICENSE-content.md`).
