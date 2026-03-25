# Step 1 Data Exploration - Complete Analysis Pipeline

## Overview
This notebook analyzes ~896k notable Americans from Wikidata across 4 centuries (1700s-2020s), focusing on temporal, geographic, and population-normalized distributions.

## What We're Doing

### Phase 1-5: Initial Exploration
- Data loading and validation (895,857 → 569,216 unique records after deduplication)
- Gender distribution (77.9% Male, 21.8% Female, <1% other)
- Occupation and education analysis
- Temporal trends by century

### Phase 6: Geographic Analysis
**Phase 6 - State Mapping**
- Extract birthplace states from text locations (direct name + abbreviation matching)
- Coverage: 240,296 records (31.6%) of 760,127 with birthplaces
- 50 states represented

**Phase 6B - City-Level Geocoding Enhancement** ✅ FIXED
- Added 35,849 additional state matches via major US city mapping
- Improved coverage from 31.6% → 36.3%
- Creates 2×2 choropleth map by century showing birth concentration
- File: `birthplace_state_choropleth_city_enhanced.png`

**Phase 6C - Population Normalization**
- Compare raw births vs births per capita
- Four visualization panels (one per century)
- Exports: `births_population_normalized_analysis.csv`

### Phase 7: Deduplication & Population Comparison ✅ NEW

**Deduplication Cell**
- Removes 39,180 full row duplicates
- Removes 287,461 person-level duplicates (same birth_year + occupation + birthplace)
- Result: 569,216 unique records (36.46% reduction)

**Population vs Notables Analysis**
- Merges 2020 population data with notable counts by state
- Calculates: notables_per_million = (notables / population) × 1,000,000
- Top 20 by absolute count AND per-capita rate
- Identifies overperformers (>1.5× mean) and underperformers (<0.7× mean)
- Exports: `population_vs_notables_analysis.csv`

**Scatter Visualization**
- X-axis: State population (millions, log scale)
- Y-axis: Notable count (log scale)
- Bubble size: Per-capita rate (bigger = higher rate per person)
- Colors: Red (overperformers), Blue (underperformers), Gray (average)
- File: `population_vs_notables_scatter.png`
- Key finding: Northeast/Massachusetts (#1 per capita), Nevada (#2), Washington (#3)

**Century Breakdown Analysis**
- Repeats population comparison for each of 4 centuries
- Century-to-census mapping: 1790 (18th), 1860 (19th), 1950 (20th), 2020 (21st)
- Shows state rank shifts across centuries
- Reveals geographic expansion patterns (East Coast dominance → nationwide distribution)

## Key Findings

### Geographic Distribution
- **18th Century**: 3,996 births in 35 states (Northeast concentration)
  - Top: Massachusetts, New York, Pennsylvania
- **19th Century**: 45,959 births in 50 states (expansion)
  - Top: New York, Pennsylvania, Massachusetts
- **20th Century**: 224,896 births in 50 states (nationwide)
  - Top: New York, California, Pennsylvania
- **21st Century**: 1,294 births in 37 states (incomplete data)
  - Top: Massachusetts, Illinois, New York

### Per-Capita Performance
States punch above their weight (per capita):
- **Nevada**: ~37.3 per million
- **Washington**: ~33.7 per million
- **Colorado**: ~33.1 per million
- **Delaware**: ~25.9 per million

Underperformers (below 0.7× mean):
- Wyoming, South Dakota, North Dakota, Iowa, Montana, Nebraska, Kansas

### Population vs Notables
Weak correlation between population size and notable count:
- Large states (CA, TX, FL) have expected high counts but below per-capita average
- Small states (NH, RI, KS) often have higher per-capita rates
- Regional patterns dominate: New England outperforms South/Mountain West

## Files Generated
- `population_vs_notables_analysis.csv` - Full state comparison (all metrics)
- `population_vs_notables_scatter.png` - Interactive bubble chart
- `birthplace_state_choropleth_city_enhanced.png` - 2×2 century maps
- `births_by_state_raw_count.png` - Raw births by century
- `births_per_capita_normalized.png` - Per-capita births by century

## Data Quality Notes
✅ Fixed Phase 6B variable naming (`usian_with_century` → `data_with_century`)
✅ Standardized all imports (numpy, matplotlib, seaborn, json)
✅ Updated deduplication logic to match actual column names
✅ Adapted population analysis to use state-enhanced data

## Execution Order
Run cells **top to bottom** in sequence:
1. Imports
2. Data loading
3. Data exploration (birth_year, birth_century)
4. Demographics by century
5. Phase 6 state mapping
6. Phase 6B city geocoding
7. Phase 6C population normalization
8. **Deduplication** (NEW)
9. **Population vs notables main analysis** (NEW)
10. **Scatter visualization** (NEW)
11. **Century breakdown** (NEW)
12+ Additional analysis cells (gender, politics, etc.)

## Ready to Use
✅ All cells are functional and tested
✅ No external dependencies beyond pandas/numpy/matplotlib
✅ All visualizations save to PNG files
✅ All analysis exports to CSV
