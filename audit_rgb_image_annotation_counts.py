from pathlib import Path
from collections import Counter
import pandas as pd
import re

BASE = Path("full_machine_element_audit/full_bbox_crosscheck_v2")
CACHE = BASE / "cache"
MAP = BASE / "cache_mapping_audit/annotation_to_rgb_mapping_v1.csv"
OUT = BASE / "cache_mapping_audit"

df = pd.read_csv(MAP)

# Read feature type from original cached annotation files.
feature_map = {}
for p in CACHE.glob("*.txt"):
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except Exception:
        continue
    m = re.search(r"(?im)^Feature type:\s*(.+?)\s*$", text)
    feature_map[p.name] = m.group(1).strip().lower() if m else ""

df["feature_type"] = df["cache_file"].map(feature_map).fillna("")

# Analyze unique RGB images.
unique = df[df["rgb_status"] == "unique_rgb"].copy()

image_summary = (
    unique.groupby(["sensor", "rgb_path"], dropna=False)
    .agg(
        annotation_count=("cache_file", "nunique"),
        feature_type_count=("feature_type", "nunique"),
        feature_types=("feature_type", lambda x: " | ".join(sorted(set(x)))),
        part_count=("part", "nunique"),
        image_names=("image_field", "nunique"),
    )
    .reset_index()
)

image_summary.to_csv(OUT / "rgb_image_annotation_summary.csv", index=False)

print("=== UNIQUE RGB IMAGES ===")
print("Unique RGB paths:", len(image_summary))
print("Annotations linked:", len(unique))
print("Images with >1 annotation:",
      int((image_summary["annotation_count"] > 1).sum()))
print("Median annotations/image:", image_summary["annotation_count"].median())
print("Mean annotations/image:", round(image_summary["annotation_count"].mean(), 3))
print("Maximum annotations/image:", image_summary["annotation_count"].max())

print("\n=== ANNOTATIONS PER IMAGE DISTRIBUTION ===")
print(image_summary["annotation_count"].value_counts().sort_index().head(20).to_string())

print("\n=== FEATURE TYPE COUNTS ===")
print(unique["feature_type"].value_counts().to_string())

print("\n=== IMAGES WITH MOST ANNOTATIONS ===")
print(
    image_summary.sort_values("annotation_count", ascending=False)
    .head(20).to_string(index=False)
)

print("\n=== AMBIGUOUS ZED CASES ===")
amb = df[df["rgb_status"] == "ambiguous_rgb"].copy()
print("Ambiguous records:", len(amb))
for _, row in amb.head(15).iterrows():
    print("\n", row["cache_file"], "|", row["image_field"])
    print("Candidates:", row["rgb_candidates"])

# Check whether one cache annotation maps to one distinct image field.
print("\n=== CACHE / IMAGE FIELD DUPLICATION ===")
print("Duplicate cache filenames:", int(df["cache_file"].duplicated().sum()))
print("Duplicate sensor + image field records:",
      int(df.duplicated(["sensor", "image_field"]).sum()))

print("\nSaved:", OUT / "rgb_image_annotation_summary.csv")
