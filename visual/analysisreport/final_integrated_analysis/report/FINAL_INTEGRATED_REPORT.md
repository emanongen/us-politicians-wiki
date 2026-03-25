# Final Integrated Report: EN-DE Political Memory, Metadata, and Network Structure

## 1. Research Question
- How do institutional position, Wikipedia coverage asymmetry, and network centrality jointly shape digital memory for U.S. politicians across EN and DE Wikipedia?

## 2. Data Sources
- `final.csv` (person-level institutional and coverage features)
- `wiki_enriched.csv` (page creation dates, pageviews, edits, article length, EN/DE existence)
- `network analysis/network_outputs/*` (centrality, homophily, communities, H1-H5 verdicts)

## 3. Integration and Quality Checks
- Merge key: `person` (Wikidata URI)
- Join diagnostics:
  - uniqueness audit from `tables/key_uniqueness_audit.csv`
  - integrated row count from `tables/integrated_master_person_level.csv`
- Missingness and coverage profiles:
  - `tables/coverage_summary.csv`

## 4. Methods
- Temporal analysis:
  - creation lag: `de_page_creation_date - en_page_creation_date`
- Attention asymmetry:
  - EN/DE pageviews, edits, article-length ratios
- Network-attention coupling:
  - centrality and engagement association diagnostics
- Community interpretation:
  - community alignment and institutional composition context

## 5. Core Findings
- Fill after first full notebook execution.
- Reference generated tables and figures explicitly.

## 6. Hypothesis Synthesis (H1-H5)
- Upstream verdict source: `network analysis/network_outputs/hypothesis_verdicts_h1_h5.csv`
- Add integrated evidence notes from temporal and attention analyses.

## 7. Figures
- `figures/fig01_creation_lag_hist.png`
- `figures/fig02_pageviews_ratio_box.png`
- `figures/fig03_en_pagerank_vs_pageviews.png`
- Full index: `manifests/figure_manifest.csv`

## 8. Limitations
- Metadata completeness differs across EN-only and EN+DE cohorts.
- Temporal claims depend on availability of valid creation-date fields.
- Engagement metrics are cumulative and may reflect long-run exposure effects.

## 9. Reproducibility
- Run manifest: `manifests/run_manifest.json`
- Table manifest: `tables/table_manifest.csv`
- Figure manifest: `manifests/figure_manifest.csv`
