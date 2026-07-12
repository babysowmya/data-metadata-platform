"""
Generates a synthetic, OpenFoodFacts-shaped product catalog CSV
for the pipeline to consume. Run this once before `docker compose up`.
"""
import numpy as np
import pandas as pd

np.random.seed(42)
n = 5000

categories = ["Beverages", "Snacks", "Dairy", "Bakery", "Frozen", "Canned Goods", "Condiments", None]
brands = ["Nestle", "Danone", "Kraft", "Unilever", "Mondelez", "PepsiCo", "Coca-Cola", "Generic", None]
countries = ["France", "USA", "Germany", "Spain", "Italy", "UK", None]

df = pd.DataFrame({
    "code": [f"{np.random.randint(1000000000000, 9999999999999, dtype=np.int64)}" for _ in range(n)],
    "product_name": [f"Product {i}" if np.random.rand() > 0.05 else None for i in range(n)],
    "brands": np.random.choice(brands, n),
    "categories": np.random.choice(categories, n),
    "countries": np.random.choice(countries, n),
    "ingredients_text": [f"water, sugar, salt, ingredient_{i%50}" if np.random.rand() > 0.15 else None for i in range(n)],
    "energy_100g": np.where(np.random.rand(n) > 0.1, np.random.normal(1200, 400, n).clip(0, 4000), np.nan),
    "fat_100g": np.where(np.random.rand(n) > 0.1, np.random.normal(10, 8, n).clip(0, 100), np.nan),
    "saturated_fat_100g": np.where(np.random.rand(n) > 0.15, np.random.normal(3, 3, n).clip(0, 50), np.nan),
    "carbohydrates_100g": np.where(np.random.rand(n) > 0.1, np.random.normal(40, 20, n).clip(0, 100), np.nan),
    "sugars_100g": np.where(np.random.rand(n) > 0.1, np.random.normal(15, 12, n).clip(0, 100), np.nan),
    "proteins_100g": np.where(np.random.rand(n) > 0.1, np.random.normal(5, 4, n).clip(0, 100), np.nan),
    "salt_100g": np.where(np.random.rand(n) > 0.2, np.random.exponential(0.8, n).clip(0, 20), np.nan),
    "fiber_100g": np.where(np.random.rand(n) > 0.3, np.random.exponential(2, n).clip(0, 40), np.nan),
    "nutriscore_grade": np.random.choice(["a", "b", "c", "d", "e", None], n),
    "created_datetime": pd.date_range("2020-01-01", periods=n, freq="h").astype(str),
    "packaging": np.random.choice(["Plastic", "Glass", "Cardboard", "Metal", None], n),
})

# introduce a handful of duplicate codes so the uniqueness DQ rule has something to catch
dup_idx = np.random.choice(n, 20, replace=False)
df.loc[dup_idx, "code"] = df.loc[dup_idx[0], "code"]

df.to_csv("data/products.csv", sep="\t", index=False)
print(f"Wrote {len(df)} rows, {len(df.columns)} columns to data/products.csv")