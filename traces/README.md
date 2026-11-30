# Live run traces

These JSONL files record Agentware runs against public sources. Each file starts with a `run_start` event and ends with a `run_end` event for the same run ID. The timeline includes source requests, processing decisions, and any provider errors reported during the run. Timestamps are UTC.

| Trace | Trigger | Result |
|---|---|---|
| [run-20261130T131403Z.jsonl](run-20261130T131403Z.jsonl) | CLI | `ok` |
| [run-20261130T133455Z.jsonl](run-20261130T133455Z.jsonl) | CLI | `ok` |
| [run-20261130T134117Z.jsonl](run-20261130T134117Z.jsonl) | CLI | `ok` |
| [run-20261130T134529Z.jsonl](run-20261130T134529Z.jsonl) | CLI | `ok` |
| [run-20261130T140136Z.jsonl](run-20261130T140136Z.jsonl) | CLI | `ok` |
| [run-20261130T140836Z-2.jsonl](run-20261130T140836Z-2.jsonl) | Scheduled | `ok` |
| [run-20261130T141143Z-2.jsonl](run-20261130T141143Z-2.jsonl) | Scheduled | `ok` |
| [run-20261130T141507Z.jsonl](run-20261130T141507Z.jsonl) | Desktop Run now | `ok` |
| [run-20261130T170740Z.jsonl](run-20261130T170740Z.jsonl) | CLI, empty demo sandbox | `ok` |

The empty-sandbox demo collected 100 items from arXiv, Hugging Face, Hacker News, and OpenAI RSS and saved 66 stories. Semantic Scholar returned HTTP 429 during that run.

Agentware writes new local traces here by default when it runs from a source checkout. The repository tracks these selected examples.
