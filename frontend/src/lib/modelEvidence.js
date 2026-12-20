/**
 * How each vision model did when the team tested it. Copied from the reports in the repo;
 * assessment.test.js fails if a report changes and these numbers don't.
 */
export const MODELS = [
  {
    key: 'day_night',
    name: 'Day or night',
    data: 'ACDC, Swiss roads',
    metric: 0.9908,
    metricLabel: 'of 2,496 test photos right',
    caution: 'Found 96% of night photos. Not yet tested on Indian roads.',
    source: 'models/visibility/day_night_model_metadata.json',
  },
  {
    key: 'weather',
    name: 'Weather',
    data: 'IndiaScene365, Indian roads',
    metric: 0.991,
    metricLabel: 'of 111 test photos right',
    caution: 'Weaker on fog from other cameras: it found 56% of it.',
    source: 'reports/visibility/visibility_evaluation_report.json',
  },
  {
    key: 'night_hazards',
    name: 'Cars and people at night',
    data: 'COCO, general photos; checked on ACDC nights',
    metric: 0.7273,
    metricLabel: 'of night photos with cars were caught',
    caution: 'Found people in only 34% and bicycles in 8% of the photos that had them.',
    source: 'reports/nighttime_hazard/nighttime_hazard_evaluation_metrics.json',
  },
  {
    key: 'pothole',
    name: 'Potholes',
    data: 'BharatPotHole, Indian roads',
    metric: 0.0797,
    metricLabel: 'of test potholes found',
    caution: 'An early version that misses most potholes. Use it as a hint.',
    source: 'reports/pothole/test_evaluation_report.json',
  },
]

export const modelEvidence = (key) => MODELS.find((m) => m.key === key)
