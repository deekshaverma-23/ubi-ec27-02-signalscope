# ADR-003 — Section-aware retrieval and constrained evidence rendering

## Context

Label Q&A must be traceable to relevant, approved source sections and decline unsupported questions. Retrieval quality is not the same as answer correctness.

## Decision

Index only boxed warnings, warnings and precautions, and adverse reactions. Chunk approximately 500 characters with 80-character overlap; retain drug, SPL Set ID, section and chunk index. Encode with all-MiniLM-L6-v2 (384 dimensions) and retrieve drug-filtered pgvector cosine matches, with a 0.12 section-hint score boost and top four candidates.

The local Ollama qwen2.5:3b model selects evidence indices via JSON mode. Validate the response structure and indices against the retrieved set; render only retrieved excerpts and citations in server code. A valid empty selection returns an explicit not-found response. Malformed selection, timeout or failed verification returns an unverified response rather than an evidence-free answer or automatic similarity fallback.

## Alternatives and trade-offs

| Alternative                                                | Trade-off                                                                                        |
| ---------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| BM25 only                                                  | Reproducible lexical baseline; may miss semantic paraphrases.                                    |
| Free-text LLM answer                                       | Flexible but can introduce unsupported wording or citations.                                     |
| Semantic retrieval + validated evidence selection (chosen) | Traceable excerpts; restricted fluency and relevance still depends on retrieval/model selection. |

## Consequences and evidence

Final 18-question synthetic evaluation: 14 answerable, 4 unanswerable; BM25 11/14 (78.57%), semantic 14/14 (100%), expected section citation 14/14 (100%), refusals 4/4 (100%); zero evidence-selection errors; mean 607.16 ms, including cold first query. Results are limited to this small seeded corpus and question set.

**Related:** `ai/rag/`, `ai/eval/`, [evaluation report](../evaluation_report.md).
