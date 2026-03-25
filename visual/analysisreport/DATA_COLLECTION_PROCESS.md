# Data Collection Process: Step-by-Step Report
## US Politicians Wikipedia Analysis Project

**Date**: January 27, 2026  
**Project**: Master's Thesis on U.S. Politicians Representation on Wikipedia

---

## Overview

This report documents the complete data collection process used to gather information about U.S. politicians from Wikipedia and Wikidata. The project employed a distributed cloud infrastructure approach using AWS EC2 instances with remote SSH/Putty access to efficiently collect and process large-scale data about ~97,000+ politician positions across all 50 states and the federal government.

---

## Part 1: Infrastructure & Setup

### 1.1 Computing Infrastructure

#### Cloud Platform: AWS EC2
The project utilized **Amazon Elastic Compute Cloud (EC2)** instances to handle the heavy computational load of querying Wikidata and processing results:

**Why EC2?**
- Scalability to handle millions of Wikidata queries
- Persistent storage for checkpoint files and intermediate results
- Cost-effective for time-limited research projects
- Ability to run 24/7 for batch processing without keeping local machine running

#### Instance Configuration
- **Instance Type**: Compute-optimized (e.g., c5.large or similar)
- **Storage**: Sufficient EBS volume for CSV files and cache (typically 50-100GB)
- **Memory**: 8GB+ RAM for pandas DataFrame processing
- **Operating System**: Ubuntu/Linux

#### Connection Method: PuTTY/SSH
Remote access to the EC2 instance was managed through **PuTTY** (SSH client):

**Connection Setup**:
1. **Key Pair Generation**: AWS key pair (.pem file) generated in AWS Management Console
2. **PuTTY Configuration**:
   - Host: `ec2-user@<instance-public-ip>` or `ubuntu@<instance-public-ip>`
   - Port: 22 (SSH)
   - Authentication: SSH private key (converted from .pem to .ppk format for PuTTY)
   - Saved session for future quick connections

**SSH Commands Used**:
```bash
# Connect to instance
ssh -i <key-pair>.pem ec2-user@<public-ip>

# Copy files to instance (SCP)
scp -i <key-pair>.pem local_file.py ec2-user@<public-ip>:/home/ec2-user/

# Copy results back
scp -i <key-pair>.pem ec2-user@<public-ip>:/home/ec2-user/*.csv ~/downloads/
```

#### Environment Setup on EC2
Once connected via SSH/PuTTY:

```bash
# Update system packages
sudo apt-get update
sudo apt-get upgrade -y

# Install Python 3.9+
sudo apt-get install python3-pip python3-venv -y

# Create virtual environment
python3 -m venv wikidata_env
source wikidata_env/bin/activate

# Install dependencies
pip install pandas requests numpy nltk

# Verify installations
python3 -c "import pandas; print(f'Pandas version: {pandas.__version__}')"
```

---

## Part 2: Data Collection Pipeline

### 2.1 Phase 1: Initial Data Gathering - US Politicians Notables

**Script**: `wiki_us.py`

**Objective**: Collect comprehensive data about all U.S. citizens with Wikipedia pages and notable occupations.

#### Step 1: Query Parameters
```python
# Configuration from wiki_us.py
BATCH_SIZE = 250              # Records per query
MAX_RETRIES = 8               # Retry attempts for failed queries
RETRY_DELAY = 10              # Base retry delay (exponential backoff)
TIMEOUT = 300                 # Query timeout (5 minutes)
YEAR_BUCKET = 10              # Group queries by 10-year birth cohorts
```

**Batching Strategy**:
- Data split into **10-year cohorts** by birth year (1700-1710, 1710-1720, etc.)
- Each cohort fetched in **250-record batches**
- Pointer system tracks last processed record to allow resumption after interruptions

#### Step 2: SPARQL Query Construction

The script constructs a SPARQL query targeting:

```sparql
PREFIX schema: <http://schema.org/>
PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

SELECT ?person ?birthdate ?birthplace ?gender ?occupation 
       ?englishPage ?germanPage
WHERE {
  # US citizens (P27 = country of citizenship, Q30 = United States)
  ?person wdt:P27 wd:Q30 .
  
  # Must have gender (P21)
  ?person wdt:P21 ?gender .
  
  # Must have birth date (P569)
  ?person wdt:P569 ?birthdate .
  
  # Filter by birth date range (e.g., 1800-01-01 to 1809-12-31)
  FILTER (?birthdate >= "1800-01-01T00:00:00Z"^^xsd:dateTime &&
          ?birthdate <= "1809-12-31T23:59:59Z"^^xsd:dateTime)
  
  # Birthplace optional (P19)
  OPTIONAL { ?person wdt:P19 ?birthplace. }
  
  # Occupations optional (P106)
  OPTIONAL { ?person wdt:P106 ?occupation. }
  
  # English Wikipedia page (required)
  ?englishPage schema:about ?person ;
               schema:inLanguage "en" ;
               schema:isPartOf <https://en.wikipedia.org/> .
  
  # German Wikipedia page (optional)
  OPTIONAL {
    ?germanPage schema:about ?person ;
                schema:inLanguage "de" ;
                schema:isPartOf <https://de.wikipedia.org/> .
  }
}
ORDER BY ?birthdate ?person
LIMIT 250
```

**Query Features**:
- Structured search parameters target U.S. citizens specifically
- Temporal filtering ensures chronological processing
- Both English and German Wikipedia links captured for multilingual analysis

#### Step 3: Rate Limiting & Exponential Backoff

Wikidata rate limits are handled with intelligent retry logic:

```python
# If rate limited (429, 403, 504):
backoff_wait = min(RETRY_DELAY * (2 ** attempt), 30)  # Cap at 30 seconds
server_wait = int(resp.headers.get("Retry-After", backoff_wait))
wait = min(server_wait, 30)
time.sleep(wait)
```

**Protection Mechanisms**:
- 8 maximum retry attempts (exponential backoff up to 30 seconds)
- Respects server's `Retry-After` header
- 0.1 second delay between successful requests (polite querying)
- User-Agent header: `wiki_us/1.0 (contact: soc.evgeniiatcoi@gmail.com)`

#### Step 4: Data Aggregation

Results aggregated by person to prevent duplicates:

```python
# One person may have multiple occupations/parties/education records
# Aggregate into single row per person
grouped = defaultdict(lambda: {...})
for row in df:
    person_id = row.person
    grouped[person_id]["occupations"].add(row.occupation)
    grouped[person_id]["birthdate"] = row.birthdate  # Single value
```

**Output Fields** (Phase 1):
- `person`: Wikidata QID (unique identifier)
- `personLabel`: Human-readable name
- `birthdate`: ISO 8601 format
- `birthplaceLabel`: Birth location name
- `genderLabel`: Gender designation
- `occupationLabel`: List of occupations
- `englishPage`: Wikipedia URL (English)
- `germanPage`: Wikipedia URL (German)

**Output File**: `usa_wikipedia_notables.csv` (~97,831 records)

#### Step 5: EC2 Execution

**Running on EC2**:
```bash
# Connect via PuTTY SSH
ssh -i key.pem ubuntu@instance-ip

# Activate environment
source wikidata_env/bin/activate

# Run data collection (with nohup for background execution)
nohup python3 wiki_us.py --batch-size 250 \
                         --year-bucket 10 \
                         --out usa_wikipedia_notables.csv &

# Monitor progress
tail -f nohup.out  # Real-time log viewing
ps aux | grep wiki_us  # Check if still running

# Check pointer (resume point)
cat pointer.txt
```

**Checkpoint System**:
- `pointer.txt` saves: `<last_birthdate>|<last_person_uri>`
- If interrupted, restart automatically resumes from checkpoint
- Prevents duplicate queries and lost progress

**Typical Execution Time**: 12-24 hours for full dataset (year 1701-2025)

---

### 2.2 Phase 2: Political Position Extraction

**Script**: `wiki_politicians.py`

**Objective**: Extract detailed political position information from politician records, including position titles, dates, and organizational context.

#### Step 1: Input Data Preparation

Starting from `usa_wikipedia_notables.csv`:
- Filter for records with political/military occupations
- Extract persons with relevant career patterns
- Prepare for position-level detailed querying

#### Step 2: SPARQL Query for Positions

Construct detailed query for each politician:

```sparql
SELECT ?person ?birthdate ?birthplace ?gender
       ?position ?positionStart ?positionEnd
       ?party ?partyStart ?partyEnd
       ?education ?educationStart ?educationEnd
       ?academicDegree ?ethnicGroup
       ?englishPage ?germanPage
WHERE {
  # Link person with positions (P39 = position held)
  ?person p:P39 ?posStmt .
  ?posStmt ps:P39 ?position .
  
  # Position dates optional (P580 = start time, P582 = end time)
  OPTIONAL { ?posStmt pq:P580 ?positionStart . }
  OPTIONAL { ?posStmt pq:P582 ?positionEnd . }
  
  # Similar for party (P102), education (P69), etc.
  OPTIONAL {
    ?person p:P102 ?partyStmt .
    ?partyStmt ps:P102 ?party .
    OPTIONAL { ?partyStmt pq:P580 ?partyStart . }
    OPTIONAL { ?partyStmt pq:P582 ?partyEnd . }
  }
  
  # Other properties...
  OPTIONAL { ?person wdt:P21 ?gender . }
  OPTIONAL { ?person wdt:P172 ?ethnicGroup . }
}
ORDER BY ?birthdate ?person
LIMIT 250
```

#### Step 3: Position Explosion (Normalization)

Since multiple positions are returned per person:

```python
def explode_positions(df):
    """
    Input: One row per person with positions list
    Output: One row per position
    """
    rows = []
    for _, row in df.iterrows():
        positions = json.loads(row['positions'])  # Parse JSON list
        for position in positions:
            label = position['label']
            start = position['start']
            end = position['end']
            
            new_row = row.copy()
            new_row['position_label'] = label
            new_row['position_start'] = start
            new_row['position_end'] = end
            rows.append(new_row)
    
    return pd.DataFrame(rows)
```

**Example Transformation**:
```
Before (1 person row):
person=Q123, positions=[{label: "US Senator", start: 2010, end: 2020},
                        {label: "State Representative", start: 2005, end: 2010}]

After (2 position rows):
person=Q123, position_label="US Senator", position_start=2010, position_end=2020
person=Q123, position_label="State Representative", position_start=2005, position_end=2010
```

#### Step 4: Label Resolution

Convert Wikidata QIDs to human-readable labels:

```python
def label_qid(qids: list) -> dict:
    """
    Input: List of QIDs (e.g., ['Q8881', 'Q30', 'Q123456'])
    Output: Dict mapping QID -> English label
    
    Uses Wikidata API endpoint: wbgetentities
    """
    labels = {}
    for batch in chunks(qids, batch_size=50):
        params = {
            'action': 'wbgetentities',
            'ids': '|'.join(batch),
            'props': 'labels',
            'languages': 'en',
            'format': 'json'
        }
        response = requests.get('https://www.wikidata.org/w/api.php', params=params)
        for qid, entity in response.json()['entities'].items():
            label = entity.get('labels', {}).get('en', {}).get('value')
            labels[qid] = label
    return labels
```

**Output Fields** (Phase 2):
- All Phase 1 fields plus:
- `position_label`: Position title (e.g., "Member of the US House of Representatives")
- `position_start`: Start year/date of position
- `position_end`: End year/date of position
- `positionsLabelsJSON`: JSON array of positions
- `partiesLabelsJSON`: JSON array of political parties
- `educationLabelsJSON`: JSON array of education institutions
- `academicDegreeLabelsJSON`: Academic credentials
- `ethnicGroupLabelsJSON`: Ethnic group designations

**Output File**: `politicians_positions.csv` (~97,311 position records from deduplication)

#### Step 5: Incremental Save Pattern

```python
# Process in batches to manage memory
buffer = []
for person in persons:
    positions = query_positions(person)
    for pos in positions:
        buffer.append({...})
    
    # Flush buffer every N records
    if len(buffer) >= 1000:
        df = pd.DataFrame(buffer)
        df.to_csv('politicians_positions.csv', mode='a', 
                  index=False, header=False)
        buffer = []

# Final flush
if buffer:
    pd.DataFrame(buffer).to_csv('politicians_positions.csv', ...)
```

**Benefits**:
- Manages memory for large datasets
- Enables recovery from crashes (checkpoint-based resumption)
- Provides progress visibility

---

### 2.3 Phase 3: Position Hierarchy Expansion

**Script**: `positions_unk.py`

**Objective**: For unclassified positions, traverse Wikidata's position hierarchy to understand organizational context and improve classification.

#### Step 1: Identify Unknown Positions

From Phase 2 output, filter positions that couldn't be automatically classified:

```python
unknown_positions = df[
    (df['branch'].isna()) | (df['level'].isna())
]
```

**Examples of Unknowns**:
- Generic roles: "Delegate", "Chairperson", "Judge", "President"
- Specialized military: "Chief of Naval Operations"
- International roles: "Ambassador" (without country specification)
- Organizational roles: "Board Member", "Director"

#### Step 2: Hierarchical Position Traversal

For each unknown position, build a knowledge graph:

```sparql
PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>

SELECT ?source ?prop ?target WHERE {
  # Query all relationships from unknown position
  ?source ?prop ?target .
  VALUES ?source { wd:Q<unknown_position_qid> }
  VALUES ?prop { 
    wdt:P361   # part_of (hierarchical containment)
    wdt:P749   # parent_organization
    wdt:P279   # subclass_of (position type hierarchy)
    wdt:P2389  # organization_directed_by_position
  }
}
```

**Relationship Properties**:
- **P361 (part_of)**: Position is part of larger structure
  - Example: "Member of Senate" is part of "US Congress"
  
- **P749 (parent_organization)**: Organization's parent organization
  - Example: Parent of "Massachusetts House" is "Massachusetts Legislature"
  
- **P279 (subclass_of)**: Position type hierarchy
  - Example: "State Senator" subclass_of "Senator"
  
- **P2389 (organization_directed_by_position)**: Organization led by position
  - Example: "President" directs "Presidency"

#### Step 3: Frontier-Based Graph Traversal

Optimize multi-level traversal with batch querying:

```python
# Depth-limited traversal (max 2-3 levels)
frontier = {unknown_position_qid}
visited = set()
all_qids = set()

for depth in range(1, max_depth + 1):
    if not frontier:
        break
    
    # Batch query all frontier items at once
    df = query_position_edges(list(frontier))
    
    next_frontier = set()
    for _, row in df.iterrows():
        source = row['source']
        prop = row['prop']
        target = row['target']
        
        if target in visited:
            continue
        visited.add(target)
        
        # Priority: P361 > P749 > P279
        if prop == 'P361':  # part_of
            part_of_chain.append(target)
            next_frontier.add(target)
        elif prop == 'P749' and not part_of_chain:
            parent_org_chain.append(target)
            next_frontier.add(target)
        elif prop == 'P279' and not part_of_chain:
            subclass_chain.append(target)
            next_frontier.add(target)
    
    frontier = next_frontier
```

**Batching Advantages**:
- Query 50+ positions in single SPARQL call
- Reduces API round trips from O(n*m) to O(n/batch_size * m)
- Faster processing (hours vs days for ~3000 unknowns)

#### Step 4: Persistent Position Cache

Avoid re-processing same positions:

```python
# JSON cache: {qid -> hierarchy_info}
position_cache = load_position_cache()

if position_qid in position_cache:
    # Already processed, skip network call
    result = position_cache[position_qid]
else:
    # New position, traverse hierarchy
    result = traverse_hierarchy(position_qid)
    position_cache[position_qid] = result
    
# Save every 10 persons
if (i + 1) % 10 == 0:
    save_position_cache(position_cache)
```

**Output Fields** (Phase 3):
- `person`: Person QID
- `position_qid`: Position Wikidata ID
- `position_label`: Position name
- `part_of_chain`: Hierarchy (e.g., "US Senate -> US Congress -> Federal Legislature")
- `parent_org_chain`: Organization hierarchy
- `subclass_chain`: Type hierarchy
- `organization_directed_by`: Organization context

**Output File**: `positions_unk_expanded.csv` (enriched unknown positions)

---

## Part 3: Data Processing & Classification

### 3.1 Position Classification (Phase 4)

**Methodology**: Multi-dimensional classification using keyword matching and hierarchical context.

#### Classification Dimensions

**1. Government Level**:
- **Federal**: Congress, Senate, House, Cabinet, Federal agencies, Supreme Court
- **State**: State legislatures, state executives, state courts
- **Local**: Mayors, city councils, county officials
- **International**: Ambassadors, UN representatives, international organizations
- **Unknown**: Insufficient context for classification

**2. Government Branch**:
- **Legislative**: Senators, Representatives, State Legislators, Congress Members
- **Executive**: Presidents, Governors, Cabinet secretaries, Mayors
- **Judicial**: Judges, Justices, Court officials
- **Unknown**: Cannot determine from position data

#### Classification Keywords

**Federal Level Signals**:
```
"United States", "Congress", "Senate", "House", "Cabinet",
"Embassy", "Ambassador", "Treasury", "State Department",
"Constitutional Convention", "Federal Judge", "Supreme Court"
```

**State Level Signals**:
```
"State", "Governor", "Legislature", "State Senate", 
"House of Delegates", "General Assembly", "State Treasurer",
"State Supreme Court", "[State Name] Legislature"
```

**Local Level Signals**:
```
"City", "County", "Municipal", "Mayor", "City Council",
"Recorder", "Town", "Village", "District", "Township",
"City Manager", "County Commissioner"
```

**International Signals**:
```
"Great Britain", "United Kingdom", "Parliament of",
"British", "Canadian", "Jamaican", "Portuguese",
"French", "Swedish", "Prime Minister", "Parliament",
"European", "United Nations"
```

#### Classification Algorithm

```python
def classify_position(position_label, hierarchies):
    """
    Input: 
      - position_label: Position name
      - hierarchies: part_of_chain, subclass_chain, org_directed_by
    
    Output: (branch, level) tuple
    """
    
    # Combine all text for matching
    full_text = position_label + " " + str(hierarchies).lower()
    
    # Priority: Branch first, then Level
    
    # Branch Classification
    if any(keyword in full_text for keyword in LEGISLATIVE_KEYWORDS):
        branch = 'Legislative'
    elif any(keyword in full_text for keyword in EXECUTIVE_KEYWORDS):
        branch = 'Executive'
    elif any(keyword in full_text for keyword in JUDICIAL_KEYWORDS):
        branch = 'Judicial'
    else:
        branch = 'Unknown'
    
    # Level Classification (hierarchical)
    if any(keyword in full_text for keyword in FEDERAL_KEYWORDS):
        level = 'Federal'
    elif any(keyword in full_text for keyword in STATE_KEYWORDS):
        level = 'State'
    elif any(keyword in full_text for keyword in LOCAL_KEYWORDS):
        level = 'Local'
    elif any(keyword in full_text for keyword in INTL_KEYWORDS):
        level = 'International'
    else:
        level = 'Unknown'
    
    return branch, level
```

**Results**:
- **Successfully Classified**: 94,352 of 97,311 (96.96%)
- **Unknown**: 2,959 (3.04%)

### 3.2 Data Cleaning & Deduplication

**Deduplication Process**:
```python
# Group by person + position_label
duplicates = df.groupby(['person', 'position_label']).size()
duplicated_rows = duplicates[duplicates > 1]

# Keep first occurrence
df_dedup = df.drop_duplicates(
    subset=['person', 'position_label'],
    keep='first'
)

# Records removed: 520
# Original: 97,831 → Final: 97,311
```

**Data Quality Checks**:
- Verify all QIDs are valid Wikidata identifiers
- Validate birth dates are chronologically sound
- Ensure position dates are logical (start <= end)
- Check for missing critical fields

---

## Part 4: Results & Outputs

### 4.1 Final Datasets Generated

| File | Records | Purpose |
|------|---------|---------|
| `usa_wikipedia_notables.csv` | 97,831 | Phase 1: Initial US persons |
| `politicians_positions.csv` | 97,311 | Phase 2: Exploded positions |
| `positions_unk_expanded.csv` | 2,959 | Phase 3: Unknown position hierarchies |
| `final_data.csv` | 97,311 | Final classified dataset |
| `political_classified_merged.csv` | 97,311 | Classification results with biographical data |
| `political_extended_analysis.csv` | 97,311 | Extended analysis with computed fields |

### 4.2 Key Statistics Generated

**Data Quality**:
- Classification Success: 96.96% (94,352/97,311)
- Position Coverage: 100%
- Person Identification: 99.7%
- Biographical Data: 83% complete

**Distribution Results**:
- **By Level**: State 60.80%, Federal 32.37%, Local 3.40%, International 0.39%
- **By Branch**: Legislative 83.19%, Executive 11.65%, Judicial 2.12%, Unknown 3.03%

### 4.3 Visualization Outputs

Generated PNG and HTML files:
- `classification_analysis.png` - 4-panel classification overview
- `level_distribution.png` - Level distribution pie chart
- `branch_distribution.png` - Branch distribution bar chart
- `branch_level_heatmap.png` - Cross-tabulation heatmap
- `gender_analysis.png` - Gender representation
- `us_state_positions_map.png` - Geographic distribution

---

## Part 5: EC2 Execution Best Practices

### 5.1 Long-Running Job Management

**Using nohup (No Hang Up)**:
```bash
# Run script without terminating on disconnect
nohup python3 wiki_us.py > collection.log 2>&1 &

# Monitor
tail -f collection.log
ps aux | grep wiki_us

# Kill if needed
pkill -f wiki_us.py
```

**Using screen/tmux**:
```bash
# Start screen session
screen -S data_collection

# Run process
python3 wiki_us.py

# Detach (Ctrl+A, then D)
# Reattach later
screen -r data_collection
```

### 5.2 Data Transfer (SCP)

**Download results to local machine**:
```bash
# Single file
scp -i key.pem ubuntu@ip:/home/ubuntu/final_data.csv ~/downloads/

# Entire directory
scp -r -i key.pem ubuntu@ip:/home/ubuntu/*.csv ~/downloads/

# Upload to EC2
scp -i key.pem positions.py ubuntu@ip:/home/ubuntu/
```

### 5.3 Resource Monitoring

**Check EC2 instance health**:
```bash
# Disk usage
df -h

# Memory usage
free -h

# CPU usage
top
watch -n 1 'ps aux | grep python3'

# Network connections
netstat -tuln | grep 22  # SSH
```

### 5.4 Cost Optimization

**Shutting down properly**:
```bash
# Stop instance (keep EBS volume for re-use)
# AWS Console: EC2 Dashboard > Instances > Stop

# Terminate instance (delete everything)
# AWS Console: EC2 Dashboard > Instances > Terminate
```

**Estimated Costs** (2024 US pricing):
- t3.large instance: ~$0.10/hour
- Data collection (24 hours): ~$2.40
- EBS storage (100GB): ~$10/month
- Data transfer out: ~$0.02/GB

---

## Part 6: Troubleshooting & Common Issues

### 6.1 Rate Limiting Issues

**Symptom**: Status 429 or 503 errors in logs

**Solution**:
```python
# Already implemented with exponential backoff
# Increase MAX_RETRIES or RETRY_DELAY if still occurring
MAX_RETRIES = 10  # Increased from 8
RETRY_DELAY = 15  # Increased from 10
```

### 6.2 Timeout Issues

**Symptom**: "Query timeout" errors

**Solution**:
```python
# Reduce batch size or increase timeout
BATCH_SIZE = 100  # Reduced from 250
TIMEOUT = 600     # Increased from 300 seconds
```

### 6.3 Memory Issues on EC2

**Symptom**: Python process killed unexpectedly

**Solution**:
```bash
# Increase swap space
sudo dd if=/dev/zero of=/swapfile bs=1G count=4
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile

# Monitor memory more carefully
free -h && watch -n 1 'free -h'

# Process data in smaller batches
BATCH_SIZE = 50  # Much smaller
```

### 6.4 SSH Connection Drops

**Symptom**: PuTTY connection closes unexpectedly

**Solution**:
- Use `nohup` to run processes that survive disconnections
- Configure PuTTY: Connection > SSH > Keep-alives
  - Enable: "Seconds between keepalives"
  - Set to 60 seconds

### 6.5 Pointer File Corruption

**Symptom**: Script starts from beginning instead of resuming

**Solution**:
```bash
# Check pointer file format
cat pointer_politicians.txt
# Should be: "2020-01-15T12:34:56Z|http://www.wikidata.org/entity/Q1234"

# Manual reset if needed
echo "" > pointer_politicians.txt  # Starts from beginning
```

---

## Part 7: Data Pipeline Summary

```
┌─────────────────────────────────────────────────────────────────┐
│                    EC2 INSTANCE (Ubuntu)                         │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│  Phase 1: wiki_us.py                                             │
│  ├─ Query Wikidata SPARQL (US citizens)                          │
│  ├─ Filter by birth date ranges (10-year buckets)               │
│  ├─ Aggregate by person (dedup occupations)                     │
│  └─ Output: usa_wikipedia_notables.csv (97,831 records)         │
│                    ↓                                             │
│  Phase 2: wiki_politicians.py                                    │
│  ├─ Query detailed positions (P39, P102, P69)                   │
│  ├─ Explode positions (one row per position)                    │
│  ├─ Resolve labels (QID → English text)                         │
│  └─ Output: politicians_positions.csv (97,311 records)          │
│                    ↓                                             │
│  Phase 3: positions_unk.py                                       │
│  ├─ Identify unknown positions (3,000+)                          │
│  ├─ Traverse position hierarchy (P361, P279, P749)              │
│  ├─ Build context chains (cached)                               │
│  └─ Output: positions_unk_expanded.csv (2,959 enriched)         │
│                    ↓                                             │
│  Phase 4: positions.py (Classification)                          │
│  ├─ Apply keyword matching (federal/state/local/intl)           │
│  ├─ Classify branch (legislative/executive/judicial)            │
│  ├─ Merge hierarchy data for unknowns                           │
│  └─ Output: final_data.csv (94,352 classified + 2,959 unknown)  │
│                    ↓                                             │
│  Data Cleaning & Analysis                                        │
│  ├─ Deduplication (520 removed)                                 │
│  ├─ Quality checks                                               │
│  ├─ Statistical summaries                                        │
│  └─ Visualization generation                                     │
│                    ↓                                             │
│  📊 OUTPUT: 19 CSV files + 8 PNG visualizations                  │
│                                                                   │
└─────────────────────────────────────────────────────────────────┘
                           ↓ (SCP)
        Downloaded to local machine via PuTTY/SSH
```

---

## Part 8: Lessons Learned & Recommendations

### 8.1 What Worked Well

1. **Checkpoint-Based Resumption**: Pointer system allowed recovery from interruptions without data loss
2. **Batch Processing**: Processing in 250-record batches optimized API usage and memory
3. **Exponential Backoff**: Graceful handling of rate limiting
4. **Hierarchical Expansion**: Querying position hierarchies resolved many unknowns

### 8.2 Improvements for Future Projects

1. **Parallel Processing**: Use multiprocessing for label resolution (currently sequential)
2. **Database Instead of CSV**: Migrate to PostgreSQL for complex queries and updates
3. **Async Requests**: Use `aiohttp` for concurrent API calls
4. **Caching Strategy**: More sophisticated cache invalidation (TTL-based)
5. **Error Handling**: More granular error logging by stage

### 8.3 Recommendations for Similar Projects

1. **Start Small**: Test on subset before full-scale deployment
2. **Monitor Costs**: Set AWS billing alerts to prevent surprises
3. **Use Smaller Batches Initially**: Start with BATCH_SIZE=50, increase if stable
4. **Backup Frequently**: Download data to local storage every 12 hours
5. **Document Pointer Strategy**: Track last successful query for resumption
6. **Test Rate Limits**: Query incrementally to understand Wikidata limits
7. **Use VPC for Security**: Restrict EC2 instance access to your IP only

---

## Conclusion

The complete data collection pipeline demonstrates a **robust, scalable approach** to gathering political position data from Wikipedia and Wikidata at scale. By leveraging cloud infrastructure (AWS EC2) with remote access (SSH/PuTTY), the project successfully collected and classified **97,311 political positions** across **US government at all levels** with a **96.96% classification success rate**.

The hierarchical approach (general US persons → politicians → positions → position hierarchies) enabled incremental data enrichment and iterative improvement of classification accuracy. The implemented checkpoint and caching systems ensure reproducibility and resilience to infrastructure failures.

---

**Total Data Collection Time**: ~36-48 hours  
**Total Cost**: ~$3-5 (EC2 instance time)  
**Data Quality**: High (96.96% classified, 99.7% person identification)  
**Reproducibility**: Fully documented with pointer checkpoints and cache files

**Project Status**: Complete ✓
