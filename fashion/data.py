"""Ingestion Spark et contrôles des données H&M."""
import argparse
import json
import os
from pathlib import Path
import shutil
import tempfile
import zipfile

FILES = ("articles.csv", "customers.csv", "transactions_train.csv")
CATEGORICAL = {
    "product_type_name": "type", "product_group_name": "group",
    "colour_group_name": "colour", "graphical_appearance_name": "pattern",
    "department_name": "department",
}


def extract(source, destination):
    """Accepte un ZIP avec préfixe quelconque ou un dossier de CSV."""
    source, destination = Path(source), Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    if source.is_dir():
        result = {name: source / name for name in FILES}
        if not all(path.is_file() for path in result.values()):
            raise ValueError("Le dossier doit contenir les trois CSV H&M.")
        return result
    with zipfile.ZipFile(source) as archive:
        result = {}
        for name in FILES:
            matches = [item for item in archive.namelist() if Path(item).name == name]
            if len(matches) != 1:
                raise ValueError(f"Un seul fichier {name} est attendu dans le ZIP.")
            target = destination / name
            with archive.open(matches[0]) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)
            result[name] = target
    return result


def run(source, target, history_days=60):
    from pyspark.sql import SparkSession, functions as F

    os.environ.setdefault("SPARK_LOCAL_IP", "127.0.0.1")
    spark = (SparkSession.builder.appName("HM-fashion-ETL")
             .master(os.environ.get("SPARK_MASTER", "local[3]"))
             .config("spark.sql.shuffle.partitions", os.environ.get("SPARK_PARTITIONS", "12"))
             .config("spark.ui.enabled", "false").config("spark.sql.ansi.enabled", "false").getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")
    target = Path(target).resolve()
    target.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory() as temporary:
            files = extract(source, temporary)
            articles, customers, sales = [
                spark.read.option("header", True).option("multiLine", name == "articles.csv")
                .option("escape", '"').csv(str(files[name]))
                for name in FILES
            ]
            required = [
                {"article_id", "prod_name", "detail_desc", *CATEGORICAL},
                {"customer_id", "age"},
                {"t_dat", "customer_id", "article_id", "price", "sales_channel_id"},
            ]
            for name, frame, columns in zip(FILES, (articles, customers, sales), required):
                if missing := columns - set(frame.columns):
                    raise ValueError(f"{name} : colonnes absentes {sorted(missing)}")
            report = {
                "articles_input": articles.count(), "customers_input": customers.count(),
                "transactions_input": sales.count(), "modelling_history_days": history_days,
                "descriptions_missing": articles.where(F.col("detail_desc").isNull()).count(),
                "age_missing": customers.where(F.col("age").isNull()).count(),
            }
            articles = articles.select(
                F.trim("article_id").alias("article_id"),
                F.trim(F.coalesce("prod_name", F.lit("Article H&M"))).alias("name"),
                F.regexp_replace(F.trim(F.coalesce("detail_desc", F.lit(""))), r"\s+", " ").alias("description"),
                *[F.coalesce(F.trim(F.col(key)), F.lit("Non renseigné")).alias(value)
                  for key, value in CATEGORICAL.items()],
            ).where(F.length("article_id") > 0)
            customers = customers.select(F.trim("customer_id").alias("customer_id")).where(F.length("customer_id") > 0)
            for frame, key in ((articles, "article_id"), (customers, "customer_id")):
                if frame.groupBy(key).count().where("count > 1").limit(1).count():
                    raise ValueError(f"Clé dupliquée dans la dimension {key}")
            sales = sales.select(
                F.to_date("t_dat", "yyyy-MM-dd").alias("date"), F.trim("customer_id").alias("customer_id"),
                F.trim("article_id").alias("article_id"), F.col("price").cast("double").alias("price"),
                F.col("sales_channel_id").cast("int").alias("channel"),
            )
            valid = sales.where(
                F.col("date").isNotNull() & (F.length("customer_id") > 0) &
                (F.length("article_id") > 0) & F.col("channel").isin(1, 2) &
                F.col("price").isNotNull() & ~F.isnan("price") & (F.col("price") >= 0) &
                (F.col("price") < float("inf")))
            clean = valid.join(articles.select("article_id"), "article_id", "left_semi").join(
                customers, "customer_id", "left_semi").persist()
            totals = clean.agg(F.count("*").alias("n"), F.min("date").alias("first"),
                               F.max("date").alias("last"), F.countDistinct("date").alias("days")).first()
            if totals.days < 12:
                raise ValueError("Au moins douze dates d'achat distinctes sont nécessaires.")
            report.update(transactions_clean=totals.n, rejected_transactions=report["transactions_input"]-totals.n,
                          first_date=str(totals.first), last_date=str(totals.last), date_count=totals.days,
                          articles_clean=articles.count(), customers_clean=customers.count())
            scope = clean
            if history_days:
                scope = clean.where(F.datediff(F.lit(totals.last), "date") < history_days)
            by_day = scope.groupBy("date", "customer_id", "article_id").agg(
                F.count("*").alias("quantity"), F.avg("price").alias("average_price"),
                F.avg(F.when(F.col("channel") == 2, 1.0).otherwise(0.0)).alias("channel_2_share"))
            report["collapsed_daily_rows"] = scope.count() - by_day.count()
            report["modelling_transactions"] = scope.count()
            articles.write.mode("overwrite").parquet(str(target / "articles_clean"))
            customers.write.mode("overwrite").parquet(str(target / "customers_clean"))
            # Partitionnement journalier lu par pandas via PyArrow.
            by_day.repartition("date").write.mode("overwrite").partitionBy("date").parquet(
                str(target / "transactions_clean"))
            (target / "quality.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            return report
    finally:
        spark.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--output", default="runs/prepared")
    parser.add_argument("--history-days", type=int, default=60)
    args = parser.parse_args()
    if args.history_days < 0:
        parser.error("--history-days doit être positif ou nul")
    print(json.dumps(run(args.source, args.output, args.history_days), indent=2))
