// Power Query (M): paste in Advanced Editor of a blank query named "LoadFolder", then reference per table.
// 1) Home > Manage Parameters > New: DataFolder (Text) = C:\path\to\company-analytics-portfolio\powerbi\data\
// 2) For each table create a query like below (example: dim_customer).
let
    Source  = Csv.Document(File.Contents(DataFolder & "dim_customer.csv"),
                           [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed   = Table.TransformColumnTypes(Headers, {
                {"customer_id", type text}, {"signup_date", type date}, {"seats", Int64.Type},
                {"discount_pct", Int64.Type}, {"list_mrr", Int64.Type}, {"subscription_mrr", Int64.Type},
                {"current_mrr", Int64.Type}, {"tenure_months", Int64.Type}, {"is_churned", Int64.Type},
                {"churn_probability", type number}, {"arr_at_risk_inr", type number}},
                "en-US")
in
    Typed
// Same pattern for: fact_revenue (month = date), fact_marketing (month = date), fact_addon (start_date = date),
// nbo, churn_scores, channel_unit_economics, budget_reallocation, leakage_by_channel, leakage_by_approver, ...
