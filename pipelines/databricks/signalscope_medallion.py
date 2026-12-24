# Databricks notebook source
# MAGIC %md
# MAGIC # SignalScope: Bronze -> Silver -> Gold Medallion Pipeline (Databricks Free Edition)
# MAGIC - **Platform:** Databricks Free Edition (Serverless Spark Connect compatible, no RDD APIs)
# MAGIC - **Input:** Unity Catalog Volume `/Volumes/workspace/default/signalscope_raw/` (uploaded from `ingest_openfda.py` if outbound API access is restricted)
# MAGIC - **Output:** Managed Delta tables `faers_bronze`, `faers_silver`, `drug_event_stats_gold`, and `pipeline_dq_results`

# COMMAND ----------
import math
from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql.types import DoubleType, StructField, StructType

spark = SparkSession.builder.appName("SignalScope-Medallion").getOrCreate()

# Parameterized widgets for Databricks Job orchestration
dbutils.widgets.text("raw_volume_path", "/Volumes/workspace/default/signalscope_raw/faers_events")
dbutils.widgets.text("start_date", "20240101")
dbutils.widgets.text("end_date", "20251231")

RAW_PATH = dbutils.widgets.get("raw_volume_path")
START_DATE = dbutils.widgets.get("start_date")
END_DATE = dbutils.widgets.get("end_date")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 1. Bronze Layer: Ingest Raw FAERS JSON Pages into Delta

# COMMAND ----------
bronze_df = (
    spark.read.option("multiline", "true")
    .json(f"{RAW_PATH}/*.json")
    .withColumn("_ingested_ts", F.current_timestamp())
)

bronze_df.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable("faers_bronze")
print(f"Bronze records written: {spark.table('faers_bronze').count()}")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 2. Silver Layer: Version Deduplication, Normalization & Explosion

# COMMAND ----------
bronze_tbl = spark.table("faers_bronze")

# Keep latest safetyreportversion per safetyreportid
version_window = Window.partitionBy("safetyreportid").orderBy(F.col("safetyreportversion").cast("int").desc())

dedup_reports = (
    bronze_tbl.filter(F.col("safetyreportid").isNotNull())
    .withColumn("_rn", F.row_number().over(version_window))
    .filter(F.col("_rn") == 1)
    .drop("_rn")
)

# Explode drugs and reactions
exploded_drugs = dedup_reports.withColumn("drug_item", F.explode_outer("patient.drug")).withColumn(
    "raw_generic",
    F.coalesce(
        F.element_at(F.col("drug_item.openfda.generic_name"), 1),
        F.col("drug_item.medicinalproduct"),
    ),
)

exploded_reactions = exploded_drugs.withColumn("rx_item", F.explode_outer("patient.reaction")).select(
    F.trim(F.col("safetyreportid")).alias("safetyreportid"),
    F.col("safetyreportversion").cast("int").alias("safetyreportversion"),
    F.substring(F.col("receivedate"), 1, 8).alias("receivedate"),
    F.concat(
        F.substring(F.col("receivedate"), 1, 4),
        F.lit("Q"),
        F.ceil(F.substring(F.col("receivedate"), 5, 2).cast("int") / 3.0).cast("string"),
    ).alias("quarter"),
    F.lower(F.trim(F.col("raw_generic"))).alias("generic_drug_name"),
    F.initcap(F.trim(F.col("rx_item.reactionmeddrapt"))).alias("meddra_pt"),
    (F.col("serious") == "1").alias("is_serious"),
    (F.col("seriousnessdeath") == "1").alias("is_death"),
    (F.col("seriousnesshospitalization") == "1").alias("is_hospitalization"),
    F.coalesce(F.col("rx_item.reactionoutcome"), F.lit("6")).alias("reaction_outcome_code"),
)

silver_df = (
    exploded_reactions.filter(
        F.col("generic_drug_name").isNotNull()
        & (F.col("generic_drug_name") != "")
        & F.col("meddra_pt").isNotNull()
        & (F.col("meddra_pt") != "")
    )
    .dropDuplicates(["safetyreportid", "generic_drug_name", "meddra_pt"])
)

silver_df.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable("faers_silver")
print(f"Silver deduplicated rows: {spark.table('faers_silver').count()}")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 3. Gold Layer: 2x2 Contingency Tables (a, b, c, d), PRR, ROR & 95% Confidence Intervals

# COMMAND ----------
silver_tbl = spark.table("faers_silver")
total_n = silver_tbl.select("safetyreportid").distinct().count()

drug_totals = silver_tbl.groupBy("generic_drug_name").agg(F.countDistinct("safetyreportid").alias("drug_total"))
event_totals = silver_tbl.groupBy("meddra_pt").agg(F.countDistinct("safetyreportid").alias("event_total"))

pair_counts = silver_tbl.groupBy("generic_drug_name", "meddra_pt").agg(
    F.countDistinct("safetyreportid").alias("a_count"),
    F.countDistinct(F.when(F.col("is_serious"), F.col("safetyreportid"))).alias("serious_count"),
    F.countDistinct(F.when(F.col("is_death"), F.col("safetyreportid"))).alias("death_count"),
    F.countDistinct(F.when(F.col("is_hospitalization"), F.col("safetyreportid"))).alias("hospitalization_count"),
)

contingency_df = (
    pair_counts.join(drug_totals, on="generic_drug_name")
    .join(event_totals, on="meddra_pt")
    .withColumn("total_reports_n", F.lit(total_n))
    .withColumn("b_count", F.col("drug_total") - F.col("a_count"))
    .withColumn("c_count", F.col("event_total") - F.col("a_count"))
    .withColumn("d_count", F.lit(total_n) - (F.col("a_count") + F.col("b_count") + F.col("c_count")))
)

# Deterministic SQL expressions for PRR, ROR, and 95% CI bounds (Haldane-Anscombe 0.5 guard)
gold_df = (
    contingency_df.withColumn("aa", F.when((F.col("b_count") == 0) | (F.col("c_count") == 0), F.col("a_count") + 0.5).otherwise(F.col("a_count").cast("double")))
    .withColumn("bb", F.when((F.col("b_count") == 0) | (F.col("c_count") == 0), F.col("b_count") + 0.5).otherwise(F.col("b_count").cast("double")))
    .withColumn("cc", F.when((F.col("b_count") == 0) | (F.col("c_count") == 0), F.col("c_count") + 0.5).otherwise(F.col("c_count").cast("double")))
    .withColumn("dd", F.when((F.col("b_count") == 0) | (F.col("c_count") == 0), F.col("d_count") + 0.5).otherwise(F.col("d_count").cast("double")))
    .withColumn("prr", F.round((F.col("aa") / (F.col("aa") + F.col("bb"))) / (F.col("cc") / (F.col("cc") + F.col("dd"))), 4))
    .withColumn("se_ln_prr", F.sqrt((1.0 / F.col("aa")) - (1.0 / (F.col("aa") + F.col("bb"))) + (1.0 / F.col("cc")) - (1.0 / (F.col("cc") + F.col("dd")))))
    .withColumn("prr_ci_lower", F.round(F.exp(F.log(F.col("prr")) - 1.96 * F.col("se_ln_prr")), 4))
    .withColumn("prr_ci_upper", F.round(F.exp(F.log(F.col("prr")) + 1.96 * F.col("se_ln_prr")), 4))
    .withColumn("ror", F.round((F.col("aa") * F.col("dd")) / (F.col("bb") * F.col("cc")), 4))
    .withColumn("se_ln_ror", F.sqrt((1.0 / F.col("aa")) + (1.0 / F.col("bb")) + (1.0 / F.col("cc")) + (1.0 / F.col("dd"))))
    .withColumn("ror_ci_lower", F.round(F.exp(F.log(F.col("ror")) - 1.96 * F.col("se_ln_ror")), 4))
    .withColumn("ror_ci_upper", F.round(F.exp(F.log(F.col("ror")) + 1.96 * F.col("se_ln_ror")), 4))
    .withColumn("quarter", F.lit("ALL"))
    .withColumn("is_candidate_signal", (F.col("prr") >= 2.0) & (F.col("a_count") >= 3))
    .drop("drug_total", "event_total", "aa", "bb", "cc", "dd", "se_ln_prr", "se_ln_ror")
)

gold_df.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable("drug_event_stats_gold")
display(spark.table("drug_event_stats_gold").filter(F.col("is_candidate_signal")).orderBy(F.col("prr").desc()).limit(20))