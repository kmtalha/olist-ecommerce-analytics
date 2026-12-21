# Dataset Setup (`data/`)

Raw CSV files (`~120 MB` total) and large generated Star Schema CSVs are excluded from Git via `.gitignore` to keep the repository lightweight.

## Download Steps
1. Download the **Brazilian E-Commerce Public Dataset by Olist** from Kaggle:  
   https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce
2. Extract all 9 CSV files into `data/raw/`:
   - `olist_customers_dataset.csv`
   - `olist_geolocation_dataset.csv`
   - `olist_orders_dataset.csv`
   - `olist_order_items_dataset.csv`
   - `olist_order_payments_dataset.csv`
   - `olist_order_reviews_dataset.csv`
   - `olist_products_dataset.csv`
   - `olist_sellers_dataset.csv`
   - `product_category_name_translation.csv`
3. Run `python src/clean_data.py` from the repository root to rebuild `data/processed/star_schema/` and `data/processed/cleaned_data.csv`.
