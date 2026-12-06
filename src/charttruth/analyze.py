from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import duckdb
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm

from .metamorphic import compute_metamorphic_consistency
from .probes import classify_decomposition, compute_perception_reasoning_summary


def cluster_bootstrap_ci(
    df: pd.DataFrame,
    value_col: str = "correct",
    cluster_col: str = "spec_id",
    n_boot: int = 400,
    seed: int = 42,
) -> tuple[float, float, float]:
    """Compute mean and 95% cluster bootstrap CI clustered by spec_id."""
    if df.empty:
        return (0.0, 0.0, 0.0)
    mean_val = float(df[value_col].astype(float).mean())
    groups = [g[value_col].astype(float).to_numpy() for _, g in df.groupby(cluster_col, sort=True)]
    if len(groups) < 2:
        return (mean_val, mean_val, mean_val)

    rng = np.random.default_rng(seed)
    n_g = len(groups)
    boots = np.empty(n_boot, dtype=np.float64)
    for b in range(n_boot):
        idx = rng.integers(0, n_g, size=n_g)
        total_sum = 0.0
        total_cnt = 0
        for g_idx in idx:
            arr = groups[g_idx]
            total_sum += float(arr.sum())
            total_cnt += len(arr)
        boots[b] = total_sum / max(total_cnt, 1)
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return (round(mean_val, 4), round(float(lo), 4), round(float(hi), 4))


def compute_ece(df: pd.DataFrame, n_bins: int = 10) -> tuple[float, float, list[dict[str, Any]]]:
    """Compute Expected Calibration Error and overconfidence rate on wrong answers."""
    sub = df.dropna(subset=["confidence"]).copy()
    if sub.empty:
        return (0.0, 0.0, [])
    sub["conf"] = sub["confidence"].astype(float).clip(0.0, 1.0)
    sub["y"] = sub["correct"].astype(float)
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    reliability: list[dict[str, Any]] = []
    n_tot = len(sub)
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        if i == n_bins - 1:
            mask = (sub["conf"] >= lo) & (sub["conf"] <= hi)
        else:
            mask = (sub["conf"] >= lo) & (sub["conf"] < hi)
        b_df = sub[mask]
        if b_df.empty:
            continue
        acc = float(b_df["y"].mean())
        conf = float(b_df["conf"].mean())
        ece += (len(b_df) / n_tot) * abs(acc - conf)
        reliability.append(
            {
                "bin_center": round((lo + hi) / 2.0, 2),
                "accuracy": round(acc, 4),
                "confidence": round(conf, 4),
                "n": int(len(b_df)),
            }
        )
    wrong = sub[sub["y"] == 0.0]
    overconf = float((wrong["conf"] >= 0.8).mean()) if not wrong.empty else 0.0
    return (round(ece, 4), round(overconf, 4), reliability)


def fit_empirical_difficulty(df: pd.DataFrame) -> dict[str, Any]:
    """Fit clustered logistic regression of correctness on difficulty axes."""
    if len(df) < 30 or df["correct"].nunique() < 2:
        return {"status": "skipped_degenerate_variance", "coefficients": {}}

    work = df.copy()
    work["y"] = work["correct"].astype(int)
    work["is_truncated"] = (work["axis_mode"] == "truncated").astype(float)
    work["is_log"] = (work["axis_mode"] == "log").astype(float)
    work["no_labels"] = (~work["data_labels"].astype(bool)).astype(float)
    work["is_degraded"] = (work["raster_tier"] != "clean").astype(float)
    work["inv_gap"] = 1.0 / work["min_gap_level"].astype(float).clip(lower=0.01)
    work["n_items_z"] = (work["n_items"].astype(float) - work["n_items"].mean()) / max(
        float(work["n_items"].std()), 1.0
    )

    cols = ["n_items_z", "inv_gap", "is_truncated", "is_log", "no_labels", "is_degraded"]
    X = sm.add_constant(work[cols], has_constant="add")
    try:
        model = sm.GLM(work["y"], X, family=sm.families.Binomial())
        res = model.fit(cov_type="cluster", cov_kwds={"groups": work["spec_id"]})
        coefs = {
            c: {
                "coef": round(float(res.params[c]), 4),
                "se": round(float(res.bse[c]), 4),
                "p_value": round(float(res.pvalues[c]), 4),
            }
            for c in cols
            if c in res.params and not math.isnan(float(res.params[c]))
        }
        return {"status": "ok", "n": int(len(work)), "coefficients": coefs}
    except Exception as exc:
        return {"status": f"fit_failed:{exc}", "coefficients": {}}


def _apply_probe_failure_linkage(df: pd.DataFrame) -> pd.DataFrame:
    """Annotate parent COMPUTE/COMPARE/COUNT failures as ARITHMETIC_ERROR vs PERCEPTION_ERROR."""
    out = df.copy()
    for model, m_df in out.groupby("model"):
        probes = m_df[m_df["role"] == "probe"]
        if probes.empty:
            continue
        p_map: dict[str, list[bool]] = {}
        for _, prow in probes.iterrows():
            pid = prow.get("parent_item_id")
            if pid:
                p_map.setdefault(str(pid), []).append(bool(prow["correct"]))
        mask_main = (out["model"] == model) & (out["role"] == "main") & (~out["correct"])
        for idx in out[mask_main].index:
            item_id = str(out.at[idx, "item_id"])
            p_list = p_map.get(item_id)
            if p_list and out.at[idx, "failure_mode"] not in ("FORMAT_ERROR", "REFUSAL"):
                decomp = classify_decomposition(False, p_list)
                if decomp in ("ARITHMETIC_ERROR", "PERCEPTION_ERROR"):
                    out.at[idx, "failure_mode"] = decomp
    return out


def _plot_figures(
    main_df: pd.DataFrame,
    all_df: pd.DataFrame,
    controls_summary: dict[str, Any],
    analysis: dict[str, Any],
    report_dir: Path,
) -> dict[str, str]:
    report_dir.mkdir(parents=True, exist_ok=True)
    figs: dict[str, str] = {}

    # 1. Hero figure: accuracy vs composite difficulty bin per model
    if not main_df.empty:
        fig, ax = plt.subplots(figsize=(7.5, 4.4))
        tmp = main_df.copy()
        tmp["diff_bin"] = pd.cut(tmp["difficulty_score"], bins=[0.0, 0.25, 0.45, 0.65, 1.0], include_lowest=True)
        for model, m_df in tmp.groupby("model", sort=True):
            grp = m_df.groupby("diff_bin", observed=False)["correct"].agg(["mean", "count"])
            xs = [str(b) for b in grp.index]
            ys = [float(v) * 100.0 if not math.isnan(float(v)) else 0.0 for v in grp["mean"]]
            ax.plot(xs, ys, marker="o", linewidth=2, label=f"{model} (n={len(m_df)})")
        ax.set_ylim(-5, 105)
        ax.set_xlabel("Composite Difficulty Bin")
        ax.set_ylabel("Accuracy (%)")
        ax.set_title("Model Accuracy vs Composite Difficulty")
        ax.grid(True, alpha=0.3)
        ax.legend(fontsize=8)
        fig.tight_layout()
        p1 = report_dir / "fig_accuracy_difficulty.png"
        fig.savefig(p1, dpi=140)
        plt.close(fig)
        figs["difficulty"] = p1.name

    # 2. Heatmap: chart_type x question_type for first non-mock model or best non-oracle model
    non_oracle = [m for m in sorted(main_df["model"].unique()) if m != "oracle"]
    focus_model = non_oracle[0] if non_oracle else (sorted(main_df["model"].unique())[0] if not main_df.empty else None)
    if focus_model:
        sub = main_df[main_df["model"] == focus_model]
        piv = sub.pivot_table(index="chart_type", columns="question_type", values="correct", aggfunc="mean")
        cnt = sub.pivot_table(index="chart_type", columns="question_type", values="correct", aggfunc="count")
        if not piv.empty:
            fig, ax = plt.subplots(figsize=(9.0, 4.6))
            mat = piv.to_numpy(dtype=float) * 100.0
            im = ax.imshow(np.nan_to_num(mat, nan=-10.0), cmap="YlGnBu", vmin=0, vmax=100, aspect="auto")
            ax.set_xticks(range(len(piv.columns)))
            ax.set_xticklabels(piv.columns, rotation=30, ha="right", fontsize=8)
            ax.set_yticks(range(len(piv.index)))
            ax.set_yticklabels(piv.index, fontsize=9)
            for i in range(len(piv.index)):
                for j in range(len(piv.columns)):
                    n_cell = cnt.iloc[i, j] if not pd.isna(cnt.iloc[i, j]) else 0
                    val = piv.iloc[i, j]
                    lbl = f"{val*100:.0f}%\n(n={int(n_cell)})" if not pd.isna(val) else "-"
                    ax.text(j, i, lbl, ha="center", va="center", fontsize=7, color="#111827")
            ax.set_title(f"Accuracy Heatmap ({focus_model})")
            fig.colorbar(im, ax=ax, label="Accuracy (%)")
            fig.tight_layout()
            p2 = report_dir / "fig_heatmap.png"
            fig.savefig(p2, dpi=140)
            plt.close(fig)
            figs["heatmap"] = p2.name

    # 3. Controls comparison (main vs blind vs mismatched)
    headline = analysis.get("headline", {})
    if headline:
        models = sorted(headline.keys())
        main_acc = [headline[m]["accuracy"] * 100.0 for m in models]
        blind_acc = [controls_summary.get("blind", {}).get(m, {}).get("accuracy", 0.0) * 100.0 for m in models]
        mm_acc = [controls_summary.get("mismatched", {}).get(m, {}).get("accuracy", 0.0) * 100.0 for m in models]
        x = np.arange(len(models))
        w = 0.25
        fig, ax = plt.subplots(figsize=(7.5, 4.2))
        ax.bar(x - w, main_acc, width=w, label="With Image (Main)", color="#2563eb")
        ax.bar(x, blind_acc, width=w, label="Blind (No Image)", color="#f59e0b")
        ax.bar(x + w, mm_acc, width=w, label="Mismatched Image", color="#ef4444")
        ax.set_xticks(x)
        ax.set_xticklabels(models, rotation=15, ha="right", fontsize=8)
        ax.set_ylim(0, 108)
        ax.set_ylabel("Accuracy (%)")
        ax.set_title("Image Necessity Controls")
        ax.legend(fontsize=8)
        ax.grid(axis="y", alpha=0.3)
        fig.tight_layout()
        p3 = report_dir / "fig_controls.png"
        fig.savefig(p3, dpi=140)
        plt.close(fig)
        figs["controls"] = p3.name

    # 4. Calibration reliability diagram
    cal = analysis.get("calibration", {})
    if cal:
        fig, ax = plt.subplots(figsize=(5.5, 4.5))
        ax.plot([0, 1], [0, 1], linestyle="--", color="#6b7280", label="Perfect calibration")
        for m, info in sorted(cal.items()):
            rel = info.get("reliability", [])
            if rel:
                ax.plot(
                    [r["confidence"] for r in rel],
                    [r["accuracy"] for r in rel],
                    marker="o",
                    label=f"{m} (ECE={info['ece']:.3f})",
                )
        ax.set_xlabel("Mean Confidence")
        ax.set_ylabel("Observed Accuracy")
        ax.set_title("Reliability Diagram")
        ax.set_xlim(0, 1.02)
        ax.set_ylim(0, 1.02)
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.3)
        fig.tight_layout()
        p4 = report_dir / "fig_calibration.png"
        fig.savefig(p4, dpi=140)
        plt.close(fig)
        figs["calibration"] = p4.name

    # 5. Failure taxonomy bar chart
    if not main_df.empty:
        wrong = main_df[main_df["failure_mode"] != "CORRECT"]
        if not wrong.empty:
            counts = wrong.groupby(["failure_mode", "model"]).size().unstack(fill_value=0)
            fig, ax = plt.subplots(figsize=(8.0, 4.2))
            counts.plot(kind="bar", ax=ax)
            ax.set_ylabel("Error Count")
            ax.set_title("Failure Mode Taxonomy Across Models")
            ax.tick_params(axis="x", rotation=25)
            ax.grid(axis="y", alpha=0.3)
            fig.tight_layout()
            p5 = report_dir / "fig_taxonomy.png"
            fig.savefig(p5, dpi=140)
            plt.close(fig)
            figs["taxonomy"] = p5.name

    return figs


def run_analysis(
    results_dir: Path,
    report_dir: Path,
    data_dir: Path | None = None,
) -> dict[str, Any]:
    eval_path = results_dir / "eval_results.jsonl"
    rows: list[dict[str, Any]] = []
    if eval_path.exists():
        rows = [json.loads(line) for line in eval_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    else:
        for csv_path in sorted(results_dir.glob("*.csv")):
            df_csv = pd.read_csv(csv_path)
            rows.extend(df_csv.to_dict(orient="records"))

    if not rows:
        raise FileNotFoundError(f"No evaluation results found in {results_dir}")

    df = pd.DataFrame(rows)
    for col, default in (
        ("role", "main"),
        ("spec_id", "unknown"),
        ("confidence", 0.5),
        ("format_error", False),
        ("refusal", False),
        ("failure_mode", "OTHER"),
        ("latency_ms", 0.0),
        ("cost_usd", 0.0),
        ("prompt_tokens", 0),
        ("completion_tokens", 0),
        ("difficulty_score", 0.0),
        ("raster_tier", "clean"),
        ("axis_mode", "linear_zero"),
        ("data_labels", False),
        ("n_items", 0),
        ("min_gap_level", 0.05),
        ("label_rotation", 0),
        ("legend_similarity", "none"),
        ("distractors", 0),
    ):
        if col not in df.columns:
            df[col] = default

    df = _apply_probe_failure_linkage(df)
    parquet_df = df.copy()
    for mixed_col in ("gold", "parsed_answer"):
        if mixed_col in parquet_df.columns:
            parquet_df[mixed_col] = parquet_df[mixed_col].apply(
                lambda v: json.dumps(v) if isinstance(v, (list, dict, bool)) else ("" if v is None else str(v))
            )
    parquet_path = results_dir / "results.parquet"
    parquet_df.to_parquet(parquet_path, index=False)

    main_df = df[df["role"] == "main"].copy()
    con = duckdb.connect(database=":memory:")
    con.register("results", df)
    con.register("main_results", main_df)

    # E1 Headline accuracy + cluster bootstrap CI + E14 cost/latency
    headline: dict[str, Any] = {}
    for model, m_df in main_df.groupby("model", sort=True):
        acc, ci_lo, ci_hi = cluster_bootstrap_ci(m_df)
        headline[str(model)] = {
            "accuracy": acc,
            "ci_low": ci_lo,
            "ci_high": ci_hi,
            "n": int(len(m_df)),
            "format_error_rate": round(float(m_df["format_error"].astype(bool).mean()), 4),
            "refusal_rate": round(float(m_df["refusal"].astype(bool).mean()), 4),
            "mean_latency_ms": round(float(m_df["latency_ms"].astype(float).mean()), 2),
            "total_cost_usd": round(float(m_df["cost_usd"].astype(float).sum()), 5),
            "total_tokens": int(m_df["prompt_tokens"].sum() + m_df["completion_tokens"].sum()),
        }

    # E2 Chart type x question type via DuckDB
    e2_rows = con.execute(
        """
        SELECT model, chart_type, question_type,
               AVG(CAST(correct AS DOUBLE)) AS accuracy,
               COUNT(*) AS n
        FROM main_results
        GROUP BY model, chart_type, question_type
        ORDER BY model, chart_type, question_type
        """
    ).fetchall()
    by_chart_question: list[dict[str, Any]] = [
        {
            "model": r[0],
            "chart_type": r[1],
            "question_type": r[2],
            "accuracy": round(float(r[3]), 4),
            "n": int(r[4]),
            "low_n": int(r[4]) < 15,
        }
        for r in e2_rows
    ]

    # E3 Difficulty slices + empirical difficulty logistic regression
    difficulty_slices: dict[str, Any] = {}
    empirical_difficulty: dict[str, Any] = {}
    for model, m_df in main_df.groupby("model", sort=True):
        slices: dict[str, dict[str, Any]] = {}
        for axis_col in ("raster_tier", "axis_mode", "data_labels", "label_rotation", "legend_similarity", "min_gap_level"):
            axis_stats: dict[str, Any] = {}
            for val, sub in m_df.groupby(axis_col, sort=True):
                acc, lo, hi = cluster_bootstrap_ci(sub, n_boot=200)
                axis_stats[str(val)] = {"accuracy": acc, "ci_low": lo, "ci_high": hi, "n": int(len(sub))}
            slices[axis_col] = axis_stats
        difficulty_slices[str(model)] = slices
        empirical_difficulty[str(model)] = fit_empirical_difficulty(m_df)

    # E5 Integrity & truncation impact on READ
    integrity_summary: dict[str, Any] = {}
    for model, m_df in main_df.groupby("model", sort=True):
        trunc_q = m_df[m_df["question_type"] == "INTEGRITY_TRUNC"]
        log_q = m_df[m_df["question_type"] == "INTEGRITY_LOG"]
        read_zero = m_df[(m_df["question_type"] == "READ") & (m_df["axis_mode"] == "linear_zero")]
        read_trunc = m_df[(m_df["question_type"] == "READ") & (m_df["axis_mode"] == "truncated")]
        integrity_summary[str(model)] = {
            "integrity_trunc_acc": round(float(trunc_q["correct"].mean()), 4) if not trunc_q.empty else None,
            "integrity_trunc_n": int(len(trunc_q)),
            "integrity_log_acc": round(float(log_q["correct"].mean()), 4) if not log_q.empty else None,
            "integrity_log_n": int(len(log_q)),
            "read_zero_acc": round(float(read_zero["correct"].mean()), 4) if not read_zero.empty else None,
            "read_trunc_acc": round(float(read_trunc["correct"].mean()), 4) if not read_trunc.empty else None,
        }

    # E7 Decomposition & E8 Metamorphic
    decomp_summary = compute_perception_reasoning_summary(df.to_dict(orient="records"))
    meta_summary = compute_metamorphic_consistency(df.to_dict(orient="records"))

    # E10 Calibration
    calibration: dict[str, Any] = {}
    for model, m_df in main_df.groupby("model", sort=True):
        ece, overconf, rel = compute_ece(m_df)
        calibration[str(model)] = {"ece": ece, "overconfident_wrong_rate": overconf, "reliability": rel}

    # E11 Failure taxonomy + gallery
    taxonomy_counts: dict[str, dict[str, int]] = {}
    for model, m_df in main_df.groupby("model", sort=True):
        vc = m_df["failure_mode"].value_counts().to_dict()
        taxonomy_counts[str(model)] = {str(k): int(v) for k, v in sorted(vc.items())}

    gallery: list[dict[str, Any]] = []
    item_lookup: dict[str, dict[str, Any]] = {}
    if data_dir and (data_dir / "items.jsonl").exists():
        for line in (data_dir / "items.jsonl").read_text(encoding="utf-8").splitlines():
            if line.strip():
                it = json.loads(line)
                item_lookup[it["item_id"]] = it
    wrong_rows = main_df[(~main_df["correct"]) & (main_df["model"] != "oracle")].head(12)
    for _, r in wrong_rows.iterrows():
        it = item_lookup.get(str(r["item_id"]), {})
        gallery.append(
            {
                "model": str(r["model"]),
                "item_id": str(r["item_id"]),
                "chart_type": str(r["chart_type"]),
                "question_type": str(r["question_type"]),
                "question": it.get("question", ""),
                "image_path": it.get("image_path", ""),
                "gold": str(r["gold"]),
                "predicted": str(r["parsed_answer"]),
                "failure_mode": str(r["failure_mode"]),
            }
        )

    # E12 Strengths (conditions where accuracy >= 90% and n >= 10, plus CI lower bound)
    strengths: dict[str, list[dict[str, Any]]] = {}
    for model, m_df in main_df.groupby("model", sort=True):
        strong: list[dict[str, Any]] = []
        for col in ("chart_type", "question_type", "axis_mode", "raster_tier", "data_labels"):
            for val, sub in m_df.groupby(col, sort=True):
                if len(sub) < 10:
                    continue
                acc, lo, hi = cluster_bootstrap_ci(sub, n_boot=200)
                if acc >= 0.90:
                    strong.append(
                        {
                            "slice": f"{col}={val}",
                            "accuracy": acc,
                            "ci_low": lo,
                            "ci_high": hi,
                            "n": int(len(sub)),
                        }
                    )
        strengths[str(model)] = strong

    # Controls summary if available
    controls_path = results_dir / "controls_summary.json"
    controls_summary = json.loads(controls_path.read_text(encoding="utf-8")) if controls_path.exists() else {}

    # Manifest summary if available
    manifest = {}
    if data_dir and (data_dir / "manifest.json").exists():
        manifest = json.loads((data_dir / "manifest.json").read_text(encoding="utf-8"))

    analysis: dict[str, Any] = {
        "headline": headline,
        "by_chart_question": by_chart_question,
        "difficulty_slices": difficulty_slices,
        "empirical_difficulty": empirical_difficulty,
        "integrity": integrity_summary,
        "decomposition": decomp_summary,
        "metamorphic": meta_summary,
        "controls": controls_summary,
        "calibration": calibration,
        "taxonomy": taxonomy_counts,
        "strengths": strengths,
        "failure_gallery": gallery,
        "manifest": manifest,
    }

    figures = _plot_figures(main_df, df, controls_summary, analysis, report_dir)
    analysis["figures"] = figures
    (results_dir / "analysis.json").write_text(
        json.dumps(analysis, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    con.close()
    return analysis
