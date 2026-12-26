# Blackspot Zero — Day/Night Classifier Evaluation Report

**Timestamp (UTC):** `2026-12-19T16:30:34.649574Z`  
**Dataset:** `ACDC (rgb_anon_trainvaltest)` (`1,992` train / `511` val / `2,496` test, `0` MD5 overlap, `0` scene-pair overlap)  
**Selected Model:** `random_forest` (`seed=42`)  
**Artifact:** `D:/Road Safety Hackathon/SafeWay-Twin---Team---Vision-Zero/models/visibility/day_night_classifier.joblib`

---

## 1. Validation Leaderboard

| Model | Val Accuracy | Val Macro-F1 | Val Night Recall |
|---|---:|---:|---:|
| `logistic_regression` | 0.9961 | 0.9941 | 1.0000 |
| `random_forest` | 0.9980 | 0.9970 | 1.0000 |
| `gradient_boosting` | 0.9961 | 0.9941 | 1.0000 |

---

## 2. Held-Out Test Set Evaluation (`2,496` images: `1,996` day / `500` night)

- **Accuracy:** `0.9908` (`99.08%`)
- **Macro-F1:** `0.9855`
- **Day Recall:** `0.9980` | **Night Recall:** `0.9620`
- **Confusion Matrix (`rows=true, cols=pred [day, night]`):** `[[1992, 4], [19, 481]]`
- **Day Precision/F1:** `0.9906` / `0.9943`
- **Night Precision/F1:** `0.9918` / `0.9766`

---

## 3. Domain & Provenance Guardrails

- Trained on European (Swiss) ACDC road imagery; predictions are tagged `is_verified=False` (`source_type=day_night_classifier`) in the Risk Intelligence Engine.
- Strictly separated from weather classification and from uncertified OpenCV physical sight-distance claims.