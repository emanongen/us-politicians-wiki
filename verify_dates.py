import pandas as pd

df = pd.read_csv('final_enriched.csv')

print("✓ Birthdate Verification")
print("=" * 60)
print(f"Birthdate dtype: {df['birthdate'].dtype}")
print(f"\nFirst 5 samples:")
print(df[['personLabel', 'birthdate']].head(5).to_string())
print(f"\nDate format check: {df[df['birthdate'].notna()]['birthdate'].iloc[0]}")
print(f"Format matches YYYY-MM-DD: {pd.Series(df[df['birthdate'].notna()]['birthdate']).str.match(r'^\d{4}-\d{2}-\d{2}$').all()}")
