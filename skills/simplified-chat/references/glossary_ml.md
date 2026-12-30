# ML & AI Glossary Pack

Load for model training, fine-tuning, datasets, weights, evals, or inference pipelines.

| Avoid / Ambiguous | Approved Term(s) | Locked Meaning |
| :--- | :--- | :--- |
| check dataset | `validate schema` | Verify types, shapes, and absence of NaN/corrupt rows. |
| check dataset | `audit distribution` | Measure class balance, ranges, outliers, and leakage. |
| reset weights | `reload base checkpoint` | Restore pretrained model weights from a named checkpoint. |
| reset weights | `random init` | Re-initialize model parameters from scratch. |
| train | `pretrain` / `fine-tune` / `RL post-train` | Specify exact training stage and frozen layers. |
| eval | `offline benchmark` / `online A/B` | Static dataset score vs. live traffic comparison. |

- **Locked Terms:** `checkpoint`, `lora adapter`, `quantize`, `context window`, `prompt cache`, `hallucination`, `leakage`, `pass@1`, `latency p95`, `throughput`.
