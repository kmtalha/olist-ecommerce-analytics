// ============================================================================
// Olist Brazilian E-Commerce — Power Query (M) Data Ingestion Scripts
// Update `DataFolderPath` parameter once to point to your local `data\processed` folder.
// ============================================================================

// Parameter: DataFolderPath
"C:\path\to\olist-ecommerce-analytics\data\processed" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]

// Query 1: FactOrders (Primary Delivered Orders Table)
let
    Source = Csv.Document(
        File.Contents(DataFolderPath & "\cleaned_data.csv"),
        [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]
    ),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    TypedTable = Table.TransformColumnTypes(
        PromotedHeaders,
        {
            {"order_purchase_date", type date},
            {"order_id", type text},
            {"customer_id", type text},
            {"customer_unique_id", type text},
            {"customer_zip_code_prefix", type text},
            {"customer_city", type text},
            {"customer_state", type text},
            {"customer_region", type text},
            {"product_category_group", type text},
            {"product_category_en", type text},
            {"payment_type", type text},
            {"installment_tier", type text},
            {"delivery_status", type text},
            {"buyer_segment", type text},
            {"month_completeness", type text},
            {"order_month", type text},
            {"net_revenue", type number},
            {"item_revenue", type number},
            {"freight_value", type number},
            {"payment_value", type number},
            {"item_qty", Int64.Type},
            {"review_score", Int64.Type},
            {"late_delivery_rate", type number},
            {"delivery_delay_avg", type number},
            {"delivery_lead_time_avg", type number},
            {"installments_avg", Int64.Type},
            {"freight_ratio_pct", type number}
        }
    )
in
    TypedTable

// Query 2: DimProducts (Star Schema Product Dimension)
let
    Source = Csv.Document(
        File.Contents(DataFolderPath & "\star_schema\dim_products.csv"),
        [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]
    ),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    TypedTable = Table.TransformColumnTypes(
        PromotedHeaders,
        {
            {"product_id", type text},
            {"product_category_pt", type text},
            {"product_category_en", type text},
            {"product_category_group", type text},
            {"product_photos_qty", Int64.Type},
            {"product_weight_g", type number},
            {"product_volume_cm3", type number}
        }
    )
in
    TypedTable

// Query 3: FactOrderItems (Item-Level Fact for Exact Category Revenue)
let
    Source = Csv.Document(
        File.Contents(DataFolderPath & "\star_schema\fact_order_items.csv"),
        [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]
    ),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    TypedTable = Table.TransformColumnTypes(
        PromotedHeaders,
        {
            {"order_id", type text},
            {"order_item_id", Int64.Type},
            {"product_id", type text},
            {"seller_id", type text},
            {"order_purchase_date", type date},
            {"price", type number},
            {"freight_value", type number},
            {"total_item_value", type number}
        }
    )
in
    TypedTable
