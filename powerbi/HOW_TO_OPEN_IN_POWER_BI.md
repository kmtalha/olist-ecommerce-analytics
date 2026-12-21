# How to Open `Olist_Executive_Dashboard.pbip` in Power BI Desktop

This project uses a portable Power Query parameter (`DataFolderPath` defined in `expressions.tmdl`) with **zero hardcoded personal file paths**, so it refreshes cleanly on any machine.

## Quick Setup (3 Steps)
1. **Generate local processed data** (if you just cloned the repo):
   ```powershell
   python src/clean_data.py
   ```
   This creates `data/processed/cleaned_data.csv` inside your cloned repository folder.
2. **Open & Set `DataFolderPath` in Power BI Desktop:**
   - Double-click **`Olist_Executive_Dashboard.pbip`** (default legacy PBIR format — no preview toggles required).
   - On the top ribbon, go to **Home → Transform data → Edit parameters**.
   - Set **`DataFolderPath`** to your local processed data folder (for example: `C:\Users\<you>\olist-ecommerce-analytics\data\processed`) and click **OK**.
3. **Refresh & Explore:**
   - Click **Apply changes** / **Refresh** on the Home ribbon to load all `96,478` delivered orders into the semantic model.
   - Use the **left navigation sidebar** (`Ctrl+Click` in Desktop, single click in Power BI Service) to switch across **Executive Overview**, **Category & SLA Risk**, and **EMI & Retention**.
   - *(Optional)* Use **File → Save As** to export a single-file `.pbix` for sharing.
