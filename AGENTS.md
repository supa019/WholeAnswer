# Working on WholeAnswer

Rules for anyone changing this project, including coding assistants.

- Keep the code simple enough to explain in an interview, and dependencies few.
- Never turn uncertainty into a PASS. Every verdict needs evidence.
- Tools run only with explicit approval. A read-only hint never grants it.
- Never print or save records, IDs, secrets or raw server errors. Escape server text in HTML.
- Keep every answer key away from the detector, and never edit `samples/expected.toml`
  or `samples/expected_public.toml` to match a result.
- Label invented data. Never invent measurements.
- Ask the owner before testing an external server, pushing or publishing.

Before committing, run `python -m pytest -q`, `python -m samples.demo` and
`python -m samples.evaluate`. After changing the detector, also run
`python -m samples.benchmark`. If reports changed, also run `python -m samples.site`.
