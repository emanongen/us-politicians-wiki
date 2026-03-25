import pandas as pd

df = pd.read_csv('final_enriched.csv')

# Check for language-related columns
lang_cols = [c for c in df.columns if 'language' in c.lower()]
print("Language-related columns:")
print(lang_cols)

if 'language_count' in df.columns:
    print(f"\n✓ Unified language_count found!")
    print(f"  Coverage: {df['language_count'].notna().sum()} / {len(df)} rows ({100 * df['language_count'].notna().sum() / len(df):.1f}%)")
    print(f"  Sample values: {df[df['language_count'].notna()]['language_count'].head().tolist()}")
else:
    print("\n✗ language_count column NOT found")

# Show all column names for reference
print(f"\nAll columns in final_enriched.csv:")
print(df.columns.tolist())
