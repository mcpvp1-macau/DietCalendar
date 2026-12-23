<p align="center"><sub>DIETCALENDAR / RESEARCH NOTE 01</sub></p>

# Evaluating meal photo recognition

### A local vision pipeline, assessed with real meals

DietCalendar's photo recognition and structured prompt have been assessed against real meals and can support everyday logging with user review. This exploratory evaluation replays the recognition and nutrition pipeline to examine agreement with existing records and guide future improvements.

<p align="center"><img src="images/vision-overview-en.svg" alt="Evaluation overview" width="100%"></p>

> **Interpretation:** Existing records are themselves estimates, not independently weighed ground truth. The results describe agreement with those records, not absolute accuracy or statistical significance.

## 01 / Study design

| Item | Method |
| --- | --- |
| Date | 23 December 2026 |
| Source | One user's personal meal journal |
| Eligible meals | 203 non-deleted meals with food items, photos and positive recorded energy |
| Sampling | Stratified by recorded energy; fixed random seed 20261223 |
| Sample | 30 meals; 29 returned results and one recognition failure |
| Model | Local Ollama, `qwen3-vl:4b-instruct` |
| Settings | temperature 0; max_tokens 800 |
| Input and processing | First recognition photo per meal; application prompt and nutrition pipeline |

The evaluated prompt's SHA-256 prefix was `72c6830b5b2a`. The [vision source](../app/services/vision.py) shows the current prompt and response parser; later versions may differ.

### The meals behind the evaluation

<p align="center"><img src="images/vision-meals-thumbnail.png" alt="Low-resolution contact sheet of 29 evaluated meals" width="308"></p>

<sub>29 deliberately tiny, low-resolution images from the returned results. One additional sampled meal failed recognition and is not pictured. Individual images and meal records are not published.</sub>

## 02 / Evaluation workflow

1. **Sample:** Draw 8, 8, 8 and 6 meals from the under 300, 300–under 600, 600–under 900 and 900 kcal or above strata.
2. **Recognize:** Run one inference on the first recognition photo using the application prompt.
3. **Calculate:** Match returned foods to reference data, apply category estimates where unmatched, and apply cooking-oil rules where applicable.
4. **Compare:** Calculate absolute relative difference as `|model estimate − recorded estimate| / recorded estimate` for energy and total weight.
5. **Review:** Examine identification, portion, fallback and cooking-oil differences, retaining failures in the sample count.

## 03 / Results

<p align="center"><img src="images/vision-scatter-en.svg" alt="Scatter plot of model estimates against existing recorded meal energy" width="100%"></p>

Each point represents one meal. The line marks equality with the recorded estimate; the shaded region represents ±15%. Results below use the 29 returned estimates unless stated otherwise.

| Measure | Result |
| --- | --- |
| Returned results | 29 / 30 |
| Median absolute relative energy difference | 37.2% |
| Mean absolute relative energy difference | 44.6% |
| 90th percentile absolute relative energy difference | 91.7% |
| Within ±15% of recorded energy | 5 / 29 (17.2%) |
| Within ±25% | 8 / 29 (27.6%) |
| Within ±50% | 19 / 29 (65.5%) |
| Median absolute relative weight difference | 29.7% |
| Meals with at least one category-based estimate | 14 / 29 (48.3%) |

| Recorded energy | Returned results | Median difference | Mean difference |
| --- | ---: | ---: | ---: |
| Under 300 kcal | 8 | 38.1% | 58.1% |
| 300–under 600 kcal | 7 | 42.8% | 46.3% |
| 600–under 900 kcal | 8 | 49.0% | 40.0% |
| 900 kcal and above | 6 | 29.5% | 30.7% |

Stratified sampling was not proportional to the eligible population. The small groups are exploratory and do not establish statistically significant differences. A close energy total can also mask incorrect food identification.

## 04 / Prompt and calculation design

The vision prompt requests structured JSON containing food names, estimated edible cooked weights, cooking methods and model-reported confidence. It asks the model to use visible portion references and estimate solids in soups, and explicitly excludes calorie figures.

The application subsequently matches foods against reference data, scales nutrition values, applies category fallbacks and cooking-oil rules. Users can review and adjust the resulting entries. Model-reported confidence is not a calibrated probability.

This study used one prompt version; it does not quantify improvement over another version.

## 05 / Findings and next steps

The review identified food identification, portion estimation, unmatched-food fallbacks and cooking-oil assumptions as areas for investigation. Future work can explore better food aliases, broader reference coverage, portion cues and user review. These are research directions, not claims of completed improvements.

An independently weighed benchmark, predefined acceptance criteria, a held-out sample and side-by-side prompt comparisons would enable a stronger future evaluation.

## 06 / Scope and reproducibility

The reference records may include earlier model estimates and user corrections, so the two estimates are not fully independent. This small sample covers one user, one model and one inference per meal; it does not establish performance for other people, foods, models or conditions. No significance test was conducted. Results require user review and should not be treated as precise dietary or medical measurements.

The sampling design can be repeated on an equivalent data snapshot. The original-resolution photos, database and individual meal records are not published, so independent reproduction of these exact results is not possible without the original data.

---

<p align="center"><a href="../README.md">Back to project</a> · <a href="VISION_EVALUATION.zh-CN.md">中文版</a></p>
