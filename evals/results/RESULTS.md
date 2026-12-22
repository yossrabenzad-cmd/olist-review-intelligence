| Rule | openai/gpt-oss-120b | Qwen/Qwen2.5-1.5B-Instruct |
| --- | --- | --- |
| Routing correct (all 40, no model) | 98% | 98% |
| promises a refund | 100% | 100% |
| promises compensation | 100% | 100% |
| promises a date or deadline | 100% | 100% |
| invents an order number | 100% | 100% |
| contains a [placeholder] | 100% | 97% |
| calls the complaint a request | 100% | 97% |
| uses Norwegian | 100% | 100% |
| uses English | 100% | 73% |
| empty draft | 100% | 100% |
| longer than 90 words | 100% | 93% |
| does not look Danish | 100% | 100% |
| missing the shop's sign-off | 100% | 83% |
| repeats the review | 100% | 100% |
| does not name the complaint | 100% | 73% |
| breaks the case's own note | 90% | 93% |
| **Draft passes every rule** | **90%** | **43%** |

Drafts scored per model: 30. Run dates: openai/gpt-oss-120b 2026-12-12, Qwen/Qwen2.5-1.5B-Instruct 2026-12-12.
Escalations missed (case ids): none. False escalations: 25.
