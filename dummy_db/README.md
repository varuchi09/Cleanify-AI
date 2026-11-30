# Dummy Databases for Testing

This folder contains sample databases with various data quality issues for testing the AI Data Cleaning Assistant.

## Files

### `customers.csv`
Clean customer data with 15 records. Use as reference/ground truth data.

### `products.csv`
Clean product catalog with 15 products across multiple categories.

### `orders_dirty.csv`
Order data with intentional data quality issues:
- Missing `order_id` (row 16)
- Missing `customer_id` (row 17)
- Missing `product_id` (row 17)
- Non-numeric `quantity` value "abc" (row 18)
- Various status values for testing categorization

### `employees_dirty.sql`
SQL insert statements for employee table with comprehensive data quality issues:

| Issue Type | Examples |
|------------|----------|
| **Duplicates** | EMP001, EMP002 appear twice |
| **Missing Values** | NULL emails, phones, dates, ratings |
| **Inconsistent Formats** | Phone: (555) 0116, 555.0117, +1-555-0118 |
| **Case Inconsistency** | Emails: UPPERCASE vs lowercase |
| **Salary Format Issues** | "$92,000", "87,500.00", "1500000" (outlier) |
| **Date Format Issues** | "01/15/2021", "15-03-2020", "2022.07.22" |
| **Whitespace Issues** | "  Wendy  ", "  Engineering  " |
| **Invalid Zip Codes** | "850001" (6 digits), "9810" (4 digits) |
| **Out-of-Range Values** | Performance rating: 6.0, -1 (should be 1-5) |
| **Future Dates** | Hire date: 2025-01-01, Promotion: 2024-12-01 |

## Usage

These files are designed to test various data cleaning capabilities:
- Duplicate detection and removal
- Missing value imputation
- Format standardization
- Outlier detection
- Data validation
- Type conversion
- Referential integrity checks

## Note

The `dummy_db/` folder is included in `.gitignore` by default. Remove it from `.gitignore` if you want to track these test files in version control.