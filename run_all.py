"""One command to rebuild everything:  python run_all.py   (add --notebooks to re-execute notebooks)"""
import subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STEPS = [
    ("Generate synthetic data", "src/generate_data.py"),
    ("Load SQLite warehouse + views", "src/build_db.py"),
    ("Project 1 - churn", "01_churn_prediction/churn_pipeline.py"),
    ("Project 2 - CLV vs CAC", "02_clv_vs_cac/clv_cac_pipeline.py"),
    ("Project 3 - discount leakage", "03_discount_leakage/discount_pipeline.py"),
    ("Project 4 - cross-sell", "04_cross_sell/cross_sell_pipeline.py"),
    ("Export Power BI tables", "src/export_powerbi.py"),
]
if "--notebooks" in sys.argv:
    STEPS.append(("Execute notebooks", "scripts/make_notebooks.py"))

for title, script in STEPS:
    print(f"\n=== {title} ===", flush=True)
    subprocess.run([sys.executable, str(ROOT / script)], check=True, cwd=ROOT)
print("\nAll done. Open powerbi/README.md to build the dashboard.")
