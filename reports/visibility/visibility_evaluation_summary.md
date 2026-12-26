# Blackspot Zero — Visibility Intelligence Evaluation Report

- **Selected Model:** `random_forest` (selected on `val` macro-F1=`1.0000`)
- **Primary Dataset:** IndiaScene365 (`515` train / `110` val / `111` test, `0` MD5 overlap, verified `lighting=day`)
- **ACDC (`gt_detection`):** `METADATA_ONLY_MISSING_IMAGES` (`200` train / `53` val / `125` test `night` refs; pixels absent, not fabricated)

## Untouched Test Split Metrics

- **Accuracy:** `0.9910`
- **Macro F1:** `0.9910`
- **Weighted F1:** `0.9910`

| Weather Class | Recall |
| :--- | ---: |
| clear | 1.0000 |
| foggy | 0.9722 |
| rainy | 1.0000 |

## Cross-Source Separation Check (Train A/B -> Test A/B)

- **Cross-Source Macro F1:** `0.8603` (`600` train -> `136` test images)

Confusion matrix saved to `reports\visibility\confusion_matrix_weather.png`.
