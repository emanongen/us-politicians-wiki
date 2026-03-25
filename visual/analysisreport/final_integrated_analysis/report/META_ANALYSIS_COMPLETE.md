# Meta Analysis Complete: Integrated EN-DE Political Memory Results

## How To Read This Document
- Each section gives a short result, interpretation, and uncertainty note.
- Every claim is linked to a saved table or figure in the package.
- This is the reader-friendly synthesis; the technical companion remains FINAL_INTEGRATED_REPORT.md.

## Executive Summary
- The integrated dataset merges 58,438 politician-level records and combines institutional attributes, wiki metadata, and network outputs.
- EN coverage dominates in raw visibility metrics: EN mean cumulative pageviews are substantially higher than DE means in both shared and EN-only cohorts.
- DE pages are usually created later than EN pages for shared entities (median lag positive in most institutional strata).
- Network structure findings are stable across languages: party homophily lift is strongest, followed by level and branch.
- Final hypothesis panel from network rerun indicates: H2 supported, H1 weak support, H5 partial, H4 not supported, H3 pending.

## 1. Data Integration Quality
### What Was Measured
- Person-key uniqueness and merge reliability.

### Results
- Final table: 58,438 rows, 58,438 unique person keys, 0 duplicates.
- Metadata table: 53,900 rows, 53,900 unique person keys, 0 duplicates.
- Integrated table produced 58,438 rows.

### Interpretation
- Key-level integrity is strong and suitable for person-centered analysis.
- No duplicate person-key inflation was detected in integration sources.

### Evidence
- ../tables/key_uniqueness_audit.csv
- ../tables/integrated_master_person_level.csv

### Uncertainty Note
- Non-overlap still exists because metadata coverage is smaller than final person coverage.

## 2. Coverage and Attention Asymmetry
### What Was Measured
- Cohort-level EN/DE coverage split and mean cumulative pageviews.

### Results
- Both EN+DE cohort: n=19,146; EN mean pageviews about 369,796; DE mean about 20,153.
- EN-only cohort: n=39,292; EN mean pageviews about 21,525.

### Interpretation
- Shared bilingual pages concentrate very high EN attention and much lower DE attention.
- EN-only cohort has lower average EN visibility than bilingual cohort, indicating a strong prominence selection effect into bilingual coverage.

### Evidence
- ../tables/coverage_summary.csv
- ../figures/fig02_pageviews_ratio_box.png

### Uncertainty Note
- Mean pageviews are outlier-sensitive; median and winsorized variants should be used for robustness in final inferential text.

## 3. Temporal Visibility (Creation Lag)
### What Was Measured
- DE minus EN page creation lag in days for shared-page entities.

### Results
- Overall shared-page lag distribution center is positive (DE later than EN).
- Across institutional groupings, most medians are also positive and frequently around multi-year ranges.

### Interpretation
- Temporal sequence is consistent with EN-first publishing for many entities that later receive DE coverage.
- This supports a directional descriptive pattern for cross-edition diffusion, but not a full causal pipeline test alone.

### Evidence
- ../tables/temporal_attention_lag_by_institution.csv
- ../figures/fig01_creation_lag_hist.png

### Uncertainty Note
- Extreme negative and positive lags exist; interpretation should remain descriptive unless supplemented by stronger causal design.

## 4. Network Structure and Coupling
### What Was Measured
- EN/DE network macro-structure and homophily lifts; coupling between centrality and attention indicators.

### Results
- DE: components=261, giant component size=18,535; party homophily lift about 1.49; branch about 1.07; level about 1.24.
- EN: components=734, giant component size=50,410; party homophily lift about 1.47; branch about 1.03; level about 1.18.
- Integrated coupling table produced 58,438 rows for downstream correlation/regression analyses.

### Interpretation
- Party is the strongest institutional homophily signal in both language graphs, with level next and branch weakest.
- EN and DE show broadly similar structural patterns despite different scale.
- Coupling data are now assembled for direct tests linking prominence in network position to visibility metrics.

### Evidence
- ../../../../network analysis/network_outputs/network_summary.csv
- ../tables/network_attention_coupling_base.csv
- ../figures/fig03_en_pagerank_vs_pageviews.png

### Uncertainty Note
- Coupling scatter patterns should be quantified with robust correlations and stratified checks before formal claims.

## 5. Integrated Hypothesis Panel (H1-H5)
### Source Verdict Backbone
- H1: weak support
- H2: supported
- H3: pending
- H4: not supported
- H5: partial

### Interpretation Layer
- H1 vs H2: Structural predictors clearly outperform institutional-only features in repeated-CV model comparisons, while combined models provide modest additional uplift.
- H3: Temporal lag evidence is suggestive but current designated pipeline file is still missing in the network verdict process, so status remains pending.
- H4: Party presence saturation in both cohorts leaves little discriminative signal for this operationalization.
- H5: Coverage asymmetry direction is present (EN-only local/state concentration versus modest DE federal-exec/international enrichment), but practical effect size remains small in the federal-exec/international margin.

### Evidence
- ../../../../network analysis/network_outputs/hypothesis_verdicts_h1_h5.csv
- ../../../../network analysis/network_outputs/h1_h2_model_compare_all.csv
- ../tables/coverage_summary.csv
- ../tables/temporal_attention_lag_by_institution.csv

### Confidence Notes
- Highest confidence: H2 structural dominance, key uniqueness, and network macro-pattern replication.
- Moderate confidence: descriptive temporal and attention asymmetry direction.
- Lower confidence: broad causal interpretation of temporal diffusion without enriched pipeline metadata.

## 6. Figure-To-Table Provenance
| Figure | Purpose | Source Table |
|---|---|---|
| fig01_creation_lag_hist.png | Temporal lag distribution | temporal_attention_lag_by_institution.csv + integrated_master_person_level.csv |
| fig02_pageviews_ratio_box.png | Attention asymmetry by cohort | integrated_master_person_level.csv |
| fig03_en_pagerank_vs_pageviews.png | Network-attention coupling | network_attention_coupling_base.csv |

## 7. Limitations and Next Data Needed
- Current temporal interpretation is descriptive-first; stronger causal framing needs enriched cross-edition event timelines.
- Ratio metrics are heavy-tailed and should be paired with robust summaries.
- Community-level institutional interpretations should be extended with explicit confidence intervals and permutation baselines in integrated layer.

## 8. Artifact Checklist
- Notebook: ../notebooks/final_integrated_analysis.ipynb
- Tables index: ../tables/table_manifest.csv
- Figures index: ../manifests/figure_manifest.csv
- Evidence index: ../manifests/analysis_evidence_index.csv
- Run manifest: ../manifests/run_manifest.json
