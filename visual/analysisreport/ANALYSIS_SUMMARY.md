# Political Position Classification Analysis - Summary Report

## Overview
This analysis continued the classification of US political positions across two dimensions:
- **Branch** (Legislative, Executive, Judicial, Unknown)
- **Level** (Federal, State, Local, International, Unknown)

## Key Results

### Classification Success Rate: **96.96%**
- **Total Records**: 97,311 positions across all politicians
- **Successfully Classified**: 94,352 (96.96%)
- **Remaining Unknown**: 2,959 (3.04%)

### Level Distribution (Hierarchical Government Levels)
| Level | Count | Percentage |
|-------|-------|-----------|
| **State** | 59,167 | 60.80% |
| **Federal** | 31,502 | 32.37% |
| **Local** | 3,304 | 3.40% |
| **International** | 379 | 0.39% |
| **Unknown** | 2,959 | 3.04% |

### Branch Distribution (Government Functions)
| Branch | Count | Percentage |
|--------|-------|-----------|
| **Legislative** | 80,957 | 83.19% |
| **Executive** | 11,341 | 11.65% |
| **Judicial** | 2,065 | 2.12% |
| **Unknown** | 2,948 | 3.03% |

## Detailed Breakdown by Level

### Federal Level (31,502 records - 32.37%)
- Legislative: 28,313 (89.9%) - Congress members, Senate
- Executive: 1,788 (5.7%) - Cabinet members, ambassadors
- Judicial: 1,152 (3.7%) - Federal judges
- Unknown: 249 (0.8%)

### State Level (59,167 records - 60.80%)
- Legislative: 52,190 (88.2%) - State legislators, governors
- Executive: 5,364 (9.1%) - State executives
- Unknown: 939 (1.6%)
- Judicial: 674 (1.1%) - State judges

### Local Level (3,304 records - 3.40%)
- Executive: 2,865 (86.7%) - Mayors, local executives
- Unknown: 398 (12.0%)
- Legislative: 25 (0.8%)
- Judicial: 16 (0.5%)

### International Level (379 records - 0.39%)
- Executive: 307 (81.0%) - Ambassadors, international positions
- Unknown: 57 (15.0%)
- Legislative: 15 (4.0%)

### Unknown Level (2,959 records - 3.04%)
- Unknown Branch: 1,305 (44.1%)
- Executive: 1,017 (34.4%)
- Legislative: 414 (14.0%)
- Judicial: 223 (7.5%)

## Top 10 Most Common Positions
1. Member of the United States House of Representatives (20,945)
2. United States Senator (9,762)
3. Member of the Wisconsin State Assembly (7,359)
4. Member of the New York State Assembly (6,812)
5. Member of the Massachusetts House of Representatives (4,810)
6. Member of the Pennsylvania House of Representatives (4,661)
7. Member of the State Senate of ... (4,348)
8. Member of the Minnesota House of Representatives (3,943)
9. Member of the Illinois House of Representatives (3,913)
10. Member of the Virginia House of Delegates (3,827)

## Improvements Made in v2 Classification

### New Classifications from Expanded Position Data
- **392 positions** (11.6% of unknowns) were newly classified using hierarchical position data
- Used the following signal sources:
  - `part_of_chain`: Position hierarchy (e.g., "part of Congress", "part of Cabinet")
  - `parent_org_chain`: Parent organization information
  - `subclass_chain`: Position type relationships
  - `organization_directed_by`: Organization structure context

### Classification Keywords Used
**Federal Level**: United States, Congress, Senate, House, Cabinet, Embassy, Ambassador, Treasury, Constitutional Convention

**State Level**: State, Governor, Legislature, State Senate, House of Delegates, General Assembly, State Treasurer

**Local Level**: City, County, Municipal, Mayor, Recorder, Town, Village, District, Township

**International**: Great Britain, United Kingdom, Parliament of, British, Canadian, Jamaican, Portuguese, French, Swedish

## Remaining Unknown Positions (2,959 - 3.04%)

### Top Unknown Position Types
1. **Delegate** (317) - Generic role, needs context
2. **Chairperson** (155) - Organization-dependent role
3. **Judge** (146) - May be state or federal, needs clarification
4. **President** (141) - Organization/company roles mixed with political
5. **Board Member** (101) - Corporate or governmental board
6. **Director** (59) - Organization director roles
7. **Commissioner** (48) - Federal/state/local commissioners
8. **Prosecutor** (48) - May be federal, state, or local
9. **Trustee** (44) - Educational or organizational
10. **Chief Executive Officer** (41) - Corporate/organizational roles

### Recommendations for Further Classification
- **Generic Roles**: Require additional context matching with organization information
- **Specialized Military Positions**: (Chief of Naval Operations, etc.) - Should be classified as Federal Executive
- **International Positions**: (House of Commons Canada, etc.) - Already identified as International Legislative
- **Organizational Roles**: Some positions are from non-governmental organizations (universities, corporations)

## Output Files Generated

### Data Files
1. **final_classified_data.csv** - Complete dataset with classifications (97,311 records)
   - All 19 columns including expanded position hierarchies
   - Ready for analysis and visualization

2. **political_classified_v2.csv** - Deduplicated classification results
   - Core classification columns only

3. **political_classified.csv** - Original classification (v1)
   - For comparison with v2 improvements

### Documentation Files
1. **classification_report.txt** - Detailed text report
2. **classification_analysis.png** - 4-panel visualization showing:
   - Position Level Distribution (pie chart)
   - Position Branch Distribution (bar chart)
   - Branch × Level Cross-tabulation
   - Top 10 Most Common Positions

## Technical Details

### Data Sources
- **Primary**: `political_classified.csv` (97,831 initial records)
- **Enhancement**: `positions_unk_expanded.csv` (Wikidata hierarchical position data)
- **Merged**: Combined on `person` and `position_label` fields

### Classification Logic
- Preserved existing classifications (high priority)
- Applied keyword matching on hierarchical position chains
- Cascading classification: Federal > State > Local > International > Unknown

### Data Quality
- **Deduplication**: Removed 520 duplicate position records
- **Coverage**: 19 columns with biographical and positional data
- **Completeness**: 
  - 100% position labels
  - 99.7% person identification
  - ~41% position date range (start/end dates)
  - 83% biographical data (birth date, place, gender)

## Validation Metrics

### Branch Classification
- Legislative: 83.19% - Well-represented
- Executive: 11.65% - Government and organizational leaders
- Judicial: 2.12% - Judges and legal officials
- Unknown: 3.03% - Remaining unclassified positions

### Level Classification
- Success Rate: 96.96% (94,352 of 97,311)
- State dominance: 60.80% - Reflects state-level political emphasis
- Federal representation: 32.37% - Congress and federal positions
- Local: 3.40% - Mayors and local officials

## Next Steps / Recommendations

1. **Manual Review**: Prioritize the 2,959 unknown positions for manual enrichment
2. **Organizational Context**: Use orsganization hierarchy for disambiguating generic roles
3. **Additional Data**: Cross-reference with other ources (state records, federal databases)
4. **Machine Learning**: Train classifier on labeled data for automated prediction
5. **Temporal Analysis**: Analyze position distribution over time periods

## Files Summary
```
Generated Files:
- final_classified_data.csv (97,311 records, 19 columns)
- political_classified_v2.csv (deduplicated version)
- classification_report.txt (detailed text report)
- classification_analysis.png (visualization)
- ANALYSIS_SUMMARY.md (this file)

Reference Files:
- positions_unk_expanded.csv (hierarchical position data)
- political_classified.csv (v1 classification)
```

---
**Analysis Date**: January 27, 2026
**Classification Version**: v2
**Status**: Complete with 96.96% success rate
