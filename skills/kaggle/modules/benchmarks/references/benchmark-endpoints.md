# Benchmark Endpoints

The Kaggle MCP server has two benchmark tools. Arguments go inside a `request`
object; see [mcp-reference.md](../../references/mcp-reference.md).

## `get_benchmark_leaderboard` (read)

Reads the leaderboard of a published benchmark. It needs no credential.
Checked on 2026-09-30.

| Argument | Meaning |
|---|---|
| `ownerSlug` | The benchmark's owner, for example `kaggle` |
| `benchmarkSlug` | The benchmark, for example `icml-2025-experts` |
| `versionNumber` | Optional |

The answer has `rows`, one per model version, each with `model_version_name`,
`model_version_slug`, and `task_results`. A benchmark that does not exist
gives `Not found`.

```python
import sys

sys.path.insert(0, ".")  # run from the skill folder
from shared.mcp_client import classify_result, extract_json, mcp_call

response = mcp_call(
    "get_benchmark_leaderboard",
    {"request": {"ownerSlug": "kaggle", "benchmarkSlug": "icml-2025-experts"}},
)
if classify_result(response) == "ok":
    for row in extract_json(response)["rows"][:5]:
        print(row["model_version_name"])
```

The Kaggle CLI has the same data: `kaggle benchmarks leaderboard
kaggle/icml-2025-experts --show`.

## Benchmark Arena

Use `get_benchmark_arena_settings` to read voting and gallery configuration,
and `list_benchmark_arena_combinations` to list opted-in task and candidate
pairs. Both take an `ownerSlug`, `benchmarkSlug`, and optional `versionNumber`
inside `request`. For `kaggle/game-arena`, both required sign-in and
`benchmarkVersions.update`.

`create_benchmark_arena_settings`, `update_benchmark_arena_settings` and
`update_benchmark_arena_combinations` change the arena and require
confirmation. The settings calls take `settings`, and the update can use
`updateMask.paths`. The combinations call takes `add` or `remove` entries
with a task version and a candidate. These writes were inspected by schema.

For discovery, `search_content` supports `benchmarksOrderBy` with `Relevance`
or `Hotness`. Benchmark-only requests can still return other document types.
If you need a benchmark-only list, keep results with `document_type` equal to
`BENCHMARK`.

## `create_benchmark_task_from_prompt` (write)

Creates a benchmark task on the account from two texts: `taskDescription` and
`assertionDescription`. It was not called for this reference, because it
changes the account. Ask the user before using it, and say that it creates a
task and a backing notebook.

For writing tasks in code, use `kaggle benchmarks tasks push` with a task
file; see [benchmarks-cli.md](benchmarks-cli.md).
