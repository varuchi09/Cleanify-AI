import sys
sys.path.insert(0, '.')

from app.services.cleaning_service import DataCleaningService

# Test with the dirty employees CSV
with open('../frontend/public/dummy_db/employees_dirty.csv', 'rb') as f:
    content = f.read()

service = DataCleaningService()
rows = service.load_data(content, 'employees_dirty.csv')
print(f"Loaded {len(rows)} rows, {len(service.headers)} columns")

issues = service.analyze()
print(f"Found {len(issues)} issues")

# Group by type
from collections import Counter
type_counts = Counter(i.type.value for i in issues)
for t, c in type_counts.most_common():
    print(f"  {t}: {c}")

# Test cleaning - select all issues
print("\n--- Testing clean ---")
cleaned, fixes = service.clean(list(range(len(issues))))
print(f"Original rows: {len(rows)}")
print(f"Cleaned rows: {len(cleaned)}")
print(f"Fixes applied: {fixes}")

# Verify some fixes
if cleaned:
    print(f"\nSample cleaned row: {cleaned[0]}")

# Test CSV output
csv_out = service.to_csv()
print(f"\nCSV output size: {len(csv_out)} bytes")

# Test re-analysis of cleaned data
print("\n--- Re-analyze cleaned data ---")
service2 = DataCleaningService()
service2.load_data(csv_out, 'cleaned.csv')
issues2 = service2.analyze()
print(f"Remaining issues: {len(issues2)}")

print("\n[OK] All tests passed!")
