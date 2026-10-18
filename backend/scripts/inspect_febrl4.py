"""Look at the Febrl4 record-linkage benchmark. It only reads, and saves a raw copy."""
from pathlib import Path

import pandas as pd
from recordlinkage.datasets import load_febrl4

RAW = Path("data/raw")
RAW.mkdir(parents=True, exist_ok=True)

df_a, df_b, links = load_febrl4(return_links=True)

print("Records in A:", len(df_a), "| records in B:", len(df_b), "| true links:", len(links))
print("\nColumns:", list(df_a.columns))
print("Same columns in B:", list(df_a.columns) == list(df_b.columns))

print("\nMissing values per column (A / B):")
for column in df_a.columns:
    print(f"  {column:15} {int(df_a[column].isna().sum()):5} / {int(df_b[column].isna().sum()):5}")

print("\nFirst 3 rows of A:")
print(df_a.head(3).to_string())
print("\nFirst 3 rows of B:")
print(df_b.head(3).to_string())

print("\nFirst 3 true links:", list(links[:3]))
print("Index is unique in A:", df_a.index.is_unique, "| in B:", df_b.index.is_unique)
print(
    "Every link points to real records:",
    all(left in df_a.index and right in df_b.index for left, right in links),
)

# Raw copies, exactly as loaded. We never edit these files.
df_a.to_csv(RAW / "febrl4_A.csv")
df_b.to_csv(RAW / "febrl4_B.csv")
pd.DataFrame(list(links), columns=["rec_id_a", "rec_id_b"]).to_csv(RAW / "febrl4_links.csv", index=False)
print("\nSaved raw copies to", RAW.resolve())