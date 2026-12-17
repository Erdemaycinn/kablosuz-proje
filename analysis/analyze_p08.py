#!/usr/bin/env python3
"""Reproducible P08 statistical analysis, summary tables, and publication-grade figures.

Produces:
  - results/summary/P08_per_sta_summary.csv
  - results/summary/P08_bonus_clustered_summary.csv
  - results/summary/P08_bonus_clustered_per_sta_summary.csv
  - results/summary/P08_analysis_digest.json
  - figures/fig1_calibration_v2_groups.png
  - figures/fig2_aggregate_throughput_fairness.png
  - figures/fig3_pdr_delay_comparison.png
  - figures/fig4_spatial_performance_maps.png
  - figures/fig5_distance_vs_per_sta_kpi.png
  - figures/fig6_bonus_density_pattern_comparison.png
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import os
import statistics
import zipfile
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib-p08")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np
import pandas as pd

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 9.2,
        "axes.titlesize": 10.2,
        "axes.titleweight": "bold",
        "axes.labelsize": 9.2,
        "xtick.labelsize": 8.6,
        "ytick.labelsize": 8.6,
        "legend.fontsize": 8.0,
        "figure.dpi": 230,
        "savefig.dpi": 230,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.25,
        "grid.linestyle": "--",
    }
)

PLACEMENTS = ["center", "edge", "corner"]
PLACEMENT_TR = {"center": "Merkez\n(10, 6)", "edge": "Kenar\n(10, 0.5)", "corner": "Köşe\n(0.5, 0.5)"}
PLACEMENT_SHORT = {"center": "Merkez (10, 6)", "edge": "Kenar (10, 0.5)", "corner": "Köşe (0.5, 0.5)"}
MODELS = ["P0-textbook", "P1-calibrated"]
MODEL_LABEL = {"P0-textbook": "P0 — Teorik (n = 2,000)", "P1-calibrated": "P1 — Sınıf Medyanı v2 (n = 0,489)"}
MODEL_COLOR = {"P0-textbook": "#1f4e79", "P1-calibrated": "#d95f02"}


def mean_sd_ci95(vals: list[float]) -> tuple[float, float, float]:
    n = len(vals)
    m = statistics.fmean(vals)
    sd = statistics.stdev(vals) if n > 1 else 0.0
    ci = 1.96 * sd / math.sqrt(n) if n > 1 else 0.0
    return m, sd, ci


def summarize_aggregate(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for pl in PLACEMENTS:
        for ml in MODELS:
            sub = df[(df["ap_placement"] == pl) & (df["model_label"] == ml)]
            if sub.empty:
                continue
            rec = {
                "scenario_id": sub["scenario_id"].iloc[0],
                "ap_placement": pl,
                "model_label": ml,
                "path_loss_exponent": float(sub["path_loss_exponent"].iloc[0]),
                "replicates": len(sub),
            }
            for col in ("aggregate_throughput_mbps", "pdr_pct", "mean_delay_ms", "jain_fairness"):
                m, sd, ci = mean_sd_ci95(sub[col].astype(float).tolist())
                rec[f"{col}_mean"] = round(m, 6)
                rec[f"{col}_sd"] = round(sd, 6)
                rec[f"{col}_ci95"] = round(ci, 6)
                rec[f"{col}_min"] = round(float(sub[col].min()), 6)
                rec[f"{col}_max"] = round(float(sub[col].max()), 6)
            rows.append(rec)
    return pd.DataFrame(rows)


def summarize_per_sta(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for pl in PLACEMENTS:
        for ml in MODELS:
            sub = df[(df["ap_placement"] == pl) & (df["model_label"] == ml)]
            if sub.empty:
                continue
            for sta_id, g in sub.groupby("sta_id"):
                rec = {
                    "ap_placement": pl,
                    "model_label": ml,
                    "sta_pattern": g["sta_pattern"].iloc[0],
                    "sta_id": int(sta_id),
                    "sta_x_m": float(g["sta_x_m"].iloc[0]),
                    "sta_y_m": float(g["sta_y_m"].iloc[0]),
                    "ap_x_m": float(g["ap_x_m"].iloc[0]),
                    "ap_y_m": float(g["ap_y_m"].iloc[0]),
                    "distance_3d_m": float(g["distance_3d_m"].iloc[0]),
                    "distance_2d_m": float(g["distance_2d_m"].iloc[0]),
                    "expected_rx_dbm": float(g["expected_rx_dbm"].iloc[0]),
                    "replicates": len(g),
                }
                for col in ("throughput_mbps", "pdr_pct", "mean_delay_ms"):
                    m, sd, ci = mean_sd_ci95(g[col].astype(float).tolist())
                    rec[f"{col}_mean"] = round(m, 6)
                    rec[f"{col}_sd"] = round(sd, 6)
                    rec[f"{col}_ci95"] = round(ci, 6)
                rows.append(rec)
    return pd.DataFrame(rows)


def plot_fig1_calibration(olcumler_zip: Path, fig_path: Path) -> list[dict]:
    specs = [
        ("G01", "Ölçümler/measurement_table.csv", "pct_col0", "Bilinmiyor", "% → proxy dBm", "#7570b3", "--"),
        ("G02", "Ölçümler/RSSI_Measurements_Proje_Icin_Yapilan_Olcumler.csv", "pct", "2.4 GHz", "% → proxy dBm", "#e7298a", "--"),
        ("G03", "Ölçümler/Week02_RSSI_Measurements_grup4.csv", "pct", "5 GHz", "% → proxy dBm", "#66a61e", "--"),
        ("G04", "Ölçümler/Week02_RSSI_Measurements_MuratDemirbas.csv", "dbm", "2.4 GHz", "Doğrudan dBm", "#d95f02", "-"),
        ("G05", "Ölçümler/Week02_RSSI_Measurements_Template.csv", "dbm", "5 GHz", "Doğrudan dBm", "#1f4e79", "-"),
    ]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.25), gridspec_kw={"width_ratios": [1.15, 1.0]})
    group_info = []
    log_grid = np.linspace(0.0, math.log10(12.0), 100)

    with zipfile.ZipFile(olcumler_zip) as z:
        for gid, fname, mode, band, src_type, color, ls in specs:
            rows = list(csv.DictReader(io.StringIO(z.read(fname).decode("utf-8-sig"))))
            ds, rssis = [], []
            for r in rows:
                if mode == "pct_col0":
                    d = float(r["Distance (m)"])
                    pct = float(r["Signal (dBm or %)"].replace("%", "").strip())
                    y = -100.0 + pct / 2.0
                elif mode == "pct":
                    d = float(r["distance_m"])
                    y = -100.0 + float(r["signal_percent"]) / 2.0
                else:
                    d = float(r["distance_m"])
                    y = float(r["signal_dbm"])
                ds.append(d)
                rssis.append(y)
            xs = np.log10(ds)
            ys = np.array(rssis)
            slope, intercept = np.polyfit(xs, ys, 1)
            n_est = -slope / 10.0
            yhat = intercept + slope * xs
            r2 = float(1.0 - np.sum((ys - yhat) ** 2) / np.sum((ys - np.mean(ys)) ** 2))
            group_info.append(
                {
                    "group_id": gid,
                    "source_file": Path(fname).name,
                    "band": band,
                    "rssi_source": src_type,
                    "samples": len(ds),
                    "n": round(n_est, 6),
                    "intercept_A_dbm": round(float(intercept), 4),
                    "r_squared": round(r2, 4),
                }
            )
            ax1.scatter(xs, ys, s=16, alpha=0.42, color=color, edgecolors="none")
            ax1.plot(
                log_grid,
                intercept + slope * log_grid,
                linestyle=ls,
                linewidth=2.0,
                color=color,
                label=f"{gid} ({band}, {'dBm' if mode=='dbm' else '% proxy'}): n={n_est:.3f}, R²={r2:.2f}",
            )

    ax1.set_xlabel(r"$\log_{10}(\mathrm{Mesafe\ [m]})$  — 1, 2, 4, 8, 12 m")
    ax1.set_ylabel("RSSI / Proxy RSSI (dBm)")
    ax1.set_title("(a) 5 Sınıf Grubunun RSSI–Mesafe Regresyonu (125 Kayıt)")
    ax1.set_xticks([math.log10(d) for d in (1, 2, 4, 8, 12)])
    ax1.set_xticklabels(["0,00\n(1 m)", "0,30\n(2 m)", "0,60\n(4 m)", "0,90\n(8 m)", "1,08\n(12 m)"])
    ax1.legend(loc="lower left", frameon=True, framealpha=0.93, fontsize=7.5)

    d_curve = np.linspace(1.0, 22.0, 200)
    friis_5 = 46.427183
    curves = [
        ("P0 — Teorik (n = 2,000)", 2.0, "#1f4e79", "-", 2.3),
        ("P3 — Sınıf Q3 (n = 1,651)", 1.650886, "#7570b3", "-.", 1.6),
        ("P1 — Sınıf Medyanı v2 (n = 0,489)", 0.489060, "#d95f02", "-", 2.3),
        ("P2 — Sınıf Q1 (n = 0,321)", 0.321420, "#66a61e", ":", 1.6),
    ]
    for label, n_val, col, ls, lw in curves:
        pl = friis_5 + 10.0 * n_val * np.log10(d_curve)
        ax2.plot(d_curve, pl, label=label, color=col, linestyle=ls, linewidth=lw)

    for dist, txt, y_pos, col in [
        (10.31, "Merkez maks: 10,3 m", 61.8, "#444444"),
        (13.84, "Kenar maks: 13,8 m", 63.8, "#444444"),
        (21.28, "Köşe maks: 21,3 m", 66.5, "#b2182b"),
    ]:
        ax2.axvline(dist, color=col, linestyle="--", linewidth=0.9, alpha=0.65)
        ax2.text(dist - 0.35, y_pos, txt, rotation=90, va="top", ha="right", fontsize=7.3, color=col)

    ax2.set_xlabel("AP–STA 3B Mesafesi d (m)")
    ax2.set_ylabel("5 GHz Yol Kaybı PL(d) (dB)")
    ax2.set_title("(b) 5 GHz Friis (1 m) + Log-Distance Yol Kaybı (v2)")
    ax2.set_xlim(1, 22.5)
    ax2.set_ylim(45, 76)
    ax2.legend(loc="upper left", frameon=True, framealpha=0.93, fontsize=7.6)

    fig.tight_layout()
    fig.savefig(fig_path, bbox_inches="tight")
    plt.close(fig)
    return group_info


def plot_grouped_bars(
    raw_df: pd.DataFrame,
    sum_df: pd.DataFrame,
    metric_left: tuple[str, str, str],
    metric_right: tuple[str, str, str],
    fig_path: Path,
    suptitle: str,
) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.15))
    x = np.arange(len(PLACEMENTS))
    width = 0.34

    for ax, (col, ylabel, title) in zip(axes, [metric_left, metric_right]):
        all_means, all_cis = [], []
        for idx, ml in enumerate(MODELS):
            means, cis = [], []
            offset = -0.20 if idx == 0 else 0.20
            for pl in PLACEMENTS:
                row = sum_df[(sum_df["ap_placement"] == pl) & (sum_df["model_label"] == ml)].iloc[0]
                means.append(float(row[f"{col}_mean"]))
                cis.append(float(row[f"{col}_ci95"]))
            all_means.extend(means)
            all_cis.extend(cis)
            bars = ax.bar(
                x + offset,
                means,
                width=width,
                yerr=cis,
                capsize=4,
                color=MODEL_COLOR[ml],
                alpha=0.86,
                edgecolor="#222222",
                linewidth=0.7,
                label=MODEL_LABEL[ml],
                error_kw={"elinewidth": 1.2, "ecolor": "#111111"},
            )
            for p_idx, pl in enumerate(PLACEMENTS):
                pts = raw_df[(raw_df["ap_placement"] == pl) & (raw_df["model_label"] == ml)][col].astype(float).values
                jitter = np.linspace(-0.07, 0.07, len(pts))
                ax.scatter(
                    np.full_like(pts, x[p_idx] + offset) + jitter,
                    pts,
                    color="#111111",
                    s=14,
                    zorder=5,
                    alpha=0.72,
                )
            for b, m, ci in zip(bars, means, cis):
                if col == "jain_fairness":
                    fmt = f"{m:.6f}"
                    dy = 0.00018
                    fs = 6.7
                elif col == "aggregate_throughput_mbps":
                    fmt = f"{m:.3f}"
                    dy = 0.025
                    fs = 7.5
                elif col == "pdr_pct":
                    fmt = f"{m:.3f}%"
                    dy = 0.025
                    fs = 7.4
                else:
                    fmt = f"{m:.2f} ms"
                    dy = 0.14
                    fs = 7.6
                ax.text(
                    b.get_x() + b.get_width() / 2,
                    m + ci + dy,
                    fmt,
                    ha="center",
                    va="bottom",
                    fontsize=fs,
                    fontweight="bold",
                    color="#111111",
                )

        ax.set_xticks(x)
        ax.set_xticklabels([PLACEMENT_TR[p] for p in PLACEMENTS])
        ax.set_ylabel(ylabel)
        ax.set_title(title)
        if col == "aggregate_throughput_mbps":
            # Zoomed y-axis with clear note so tiny sub-0.02 Mbps variation and offered IP ceiling are visible
            ax.set_ylim(32.50, 32.82)
            ax.axhline(32.746667, color="#666666", linestyle=":", linewidth=1.0)
            ax.text(2.43, 32.752, "Sunulan IPv4 yükü\n(32,75 Mbps)", ha="right", va="bottom", fontsize=7.2, color="#444444")
        elif col == "jain_fairness":
            ax.set_ylim(0.9985, 1.0007)
        elif col == "pdr_pct":
            ax.set_ylim(99.70, 100.05)
        else:
            ax.set_ylim(0, max(all_means) * 1.24)

    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=2, bbox_to_anchor=(0.5, 1.01), frameon=True)
    fig.suptitle(suptitle, y=1.07, fontsize=10.6, fontweight="bold")
    fig.tight_layout()
    fig.savefig(fig_path, bbox_inches="tight")
    plt.close(fig)


def plot_spatial_maps(per_sta_sum: pd.DataFrame, fig_path: Path, title_note: str) -> None:
    fig, axes = plt.subplots(2, 3, figsize=(12.2, 6.9), sharex=True, sharey=True)
    vmin = float(per_sta_sum["mean_delay_ms_mean"].min())
    vmax = float(per_sta_sum["mean_delay_ms_mean"].max())

    sc_last = None
    for r_idx, ml in enumerate(MODELS):
        for c_idx, pl in enumerate(PLACEMENTS):
            ax = axes[r_idx, c_idx]
            sub = per_sta_sum[(per_sta_sum["model_label"] == ml) & (per_sta_sum["ap_placement"] == pl)].sort_values("sta_id")
            rect = patches.Rectangle((0, 0), 20, 12, linewidth=1.3, edgecolor="#333333", facecolor="#f8f9fa", zorder=0)
            ax.add_patch(rect)
            ap_x, ap_y = float(sub["ap_x_m"].iloc[0]), float(sub["ap_y_m"].iloc[0])

            for rad in (5, 10, 15, 20):
                circ = patches.Circle((ap_x, ap_y), rad, fill=False, edgecolor="#bbbbbb", linestyle=":", linewidth=0.8, zorder=1)
                ax.add_patch(circ)

            sc = ax.scatter(
                sub["sta_x_m"],
                sub["sta_y_m"],
                c=sub["mean_delay_ms_mean"],
                cmap="YlOrRd",
                vmin=vmin,
                vmax=vmax,
                s=150,
                edgecolors="#111111",
                linewidth=0.85,
                zorder=4,
            )
            sc_last = sc
            ax.scatter([ap_x], [ap_y], marker="*", s=270, color="#1f4e79", edgecolors="#ffffff", linewidth=0.9, zorder=6)

            for _, row in sub.iterrows():
                ax.text(
                    row["sta_x_m"],
                    row["sta_y_m"] + 0.72,
                    f"S{int(row['sta_id'])}: {row['mean_delay_ms_mean']:.2f} ms\n({row['throughput_mbps_mean']:.2f} M)",
                    ha="center",
                    va="bottom",
                    fontsize=5.8,
                    color="#111111",
                    bbox={"boxstyle": "round,pad=0.10", "facecolor": "white", "alpha": 0.80, "edgecolor": "none"},
                    zorder=5,
                )

            agg_sum = sub["throughput_mbps_mean"].sum()
            r_corr = float(np.corrcoef(sub["distance_3d_m"], sub["mean_delay_ms_mean"])[0, 1])
            ax.set_title(
                f"{'P0 (n=2,000)' if r_idx==0 else 'P1 (n=0,489)'} — {PLACEMENT_SHORT[pl]}\n"
                f"Σ={agg_sum:.2f} M | Gec.={sub['mean_delay_ms_mean'].mean():.2f} ms | r={r_corr:+.2f}",
                fontsize=8.2,
            )
            ax.set_xlim(-1.1, 21.1)
            ax.set_ylim(-0.9, 13.7)
            ax.set_aspect("equal", adjustable="box")
            ax.grid(False)
            if r_idx == 1:
                ax.set_xlabel("Oda X Ekseni (m)")
            if c_idx == 0:
                ax.set_ylabel("Oda Y Ekseni (m)")

    fig.subplots_adjust(right=0.90, hspace=0.30, wspace=0.14)
    cbar_ax = fig.add_axes([0.92, 0.14, 0.018, 0.72])
    cbar = fig.colorbar(sc_last, cax=cbar_ax)
    cbar.set_label("STA Başına Ortalama Gecikme (ms) [5 Tekrar]")
    fig.suptitle(title_note, y=0.99, fontsize=10.5, fontweight="bold")
    fig.savefig(fig_path, bbox_inches="tight")
    plt.close(fig)


def plot_distance_vs_kpi(per_sta_sum: pd.DataFrame, fig_path: Path) -> None:
    fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(12.4, 3.85))
    pl_markers = {"center": "o", "edge": "^", "corner": "D"}
    pl_tr = {"center": "Merkez", "edge": "Kenar", "corner": "Köşe"}

    for ml in MODELS:
        ml_short = "P0 (n=2,000)" if ml.startswith("P0") else "P1 (n=0,489)"
        sub_all = per_sta_sum[per_sta_sum["model_label"] == ml]
        for pl in PLACEMENTS:
            sub = sub_all[sub_all["ap_placement"] == pl]
            lbl = f"{'P0' if ml.startswith('P0') else 'P1'} — {pl_tr[pl]}"
            ax1.scatter(sub["distance_3d_m"], sub["throughput_mbps_mean"], marker=pl_markers[pl], color=MODEL_COLOR[ml], alpha=0.82, s=30, label=lbl)
            ax2.scatter(sub["distance_3d_m"], sub["mean_delay_ms_mean"], marker=pl_markers[pl], color=MODEL_COLOR[ml], alpha=0.82, s=30)
            ax3.scatter(sub["distance_3d_m"], sub["expected_rx_dbm"], marker=pl_markers[pl], color=MODEL_COLOR[ml], alpha=0.82, s=30)
        slope, intercept = np.polyfit(sub_all["distance_3d_m"], sub_all["mean_delay_ms_mean"], 1)
        xg = np.linspace(sub_all["distance_3d_m"].min(), sub_all["distance_3d_m"].max(), 50)
        r_all = float(np.corrcoef(sub_all["distance_3d_m"], sub_all["mean_delay_ms_mean"])[0, 1])
        ax2.plot(xg, intercept + slope * xg, color=MODEL_COLOR[ml], linewidth=2.1, linestyle="-", label=f"{ml_short} eğim (r={r_all:+.2f})")

    ax1.set_xlabel("AP–STA 3B Mesafesi (m)")
    ax1.set_ylabel("STA Throughput (Mbps)")
    ax1.set_title("(a) Mesafeye Göre STA Throughput")
    ax1.set_ylim(2.02, 2.065)
    ax1.axhline(2.046667, color="#666666", linestyle=":", linewidth=0.9)
    ax1.legend(ncol=2, fontsize=6.9, loc="lower left", frameon=True)

    ax2.set_xlabel("AP–STA 3B Mesafesi (m)")
    ax2.set_ylabel("STA Ortalama Gecikme (ms)")
    ax2.set_title("(b) Mesafe–Gecikme Gradyanı (P0 vs P1)")
    ax2.set_ylim(3.05, 5.45)
    ax2.legend(ncol=1, fontsize=7.6, loc="lower right", frameon=True, framealpha=0.94)

    ax3.axhline(-60.0, color="#666666", linestyle="--", linewidth=1.0, alpha=0.75)
    ax3.text(1.5, -59.0, "Yüksek MCS bölgesi\n(Prx > -60 dBm; SNR > ~34 dB)", fontsize=7.2, color="#444444")
    ax3.set_xlabel("AP–STA 3B Mesafesi (m)")
    ax3.set_ylabel("Analitik Alınan Güç Prx (dBm)")
    ax3.set_title("(c) Alınan Güç Yayılımı (SIR Mekanizması)")
    ax3.set_ylim(-63, -25)

    fig.tight_layout()
    fig.savefig(fig_path, bbox_inches="tight")
    plt.close(fig)


def plot_bonus_comparison(
    core_sum: pd.DataFrame,
    bonus_sum: pd.DataFrame,
    bonus_per_sta_sum: pd.DataFrame,
    fig_path: Path,
) -> None:
    fig = plt.figure(figsize=(12.0, 6.9))
    gs = fig.add_gridspec(2, 3, height_ratios=[1.05, 1.05], hspace=0.42, wspace=0.22)

    p0_sub = bonus_per_sta_sum[bonus_per_sta_sum["model_label"] == "P0-textbook"]
    vmin = float(p0_sub["mean_delay_ms_mean"].min())
    vmax = float(p0_sub["mean_delay_ms_mean"].max())

    sc_last = None
    top_axes = []
    for idx, pl in enumerate(PLACEMENTS):
        ax = fig.add_subplot(gs[0, idx])
        top_axes.append(ax)
        sub = p0_sub[p0_sub["ap_placement"] == pl].sort_values("sta_id")
        rect = patches.Rectangle((0, 0), 20, 12, linewidth=1.2, edgecolor="#333333", facecolor="#f8f9fa", zorder=0)
        ax.add_patch(rect)
        zone = patches.Rectangle((12.3, 2.3), 7.4, 7.4, linewidth=1.0, linestyle="--", edgecolor="#1f4e79", facecolor="#e8f1fa", alpha=0.65, zorder=1)
        ax.add_patch(zone)
        ap_x, ap_y = float(sub["ap_x_m"].iloc[0]), float(sub["ap_y_m"].iloc[0])
        sc_last = ax.scatter(
            sub["sta_x_m"],
            sub["sta_y_m"],
            c=sub["mean_delay_ms_mean"],
            cmap="YlOrRd",
            vmin=vmin,
            vmax=vmax,
            s=105,
            edgecolors="#111111",
            linewidth=0.75,
            zorder=4,
        )
        ax.scatter([ap_x], [ap_y], marker="*", s=230, color="#1f4e79", edgecolors="#ffffff", linewidth=0.8, zorder=6)
        r_corr = float(np.corrcoef(sub["distance_3d_m"], sub["mean_delay_ms_mean"])[0, 1])
        ax.set_title(
            f"Kümelenmiş (P0) — {PLACEMENT_SHORT[pl]}\nOrt. d={sub['distance_3d_m'].mean():.1f} m | r(d,gec)={r_corr:+.2f}",
            fontsize=8.4,
        )
        ax.set_xlim(-0.8, 20.8)
        ax.set_ylim(-0.8, 12.8)
        ax.set_aspect("equal", adjustable="box")
        ax.grid(False)
        ax.set_xlabel("X (m)")
        if idx == 0:
            ax.set_ylabel("Y (m)")

    cbar_ax = fig.add_axes([0.92, 0.555, 0.015, 0.30])
    cbar = fig.colorbar(sc_last, cax=cbar_ax)
    cbar.set_label("Gecikme (ms)", fontsize=8.2)

    # Bottom row: Delay comparison (left 2 cols) and PDR comparison (right 1 col)
    ax_l = fig.add_subplot(gs[1, :2])
    ax_r = fig.add_subplot(gs[1, 2])

    x = np.arange(len(PLACEMENTS))
    w = 0.19
    series = [
        (core_sum, "P0-textbook", "Grid (Çekirdek) — P0", "#1f4e79", ""),
        (bonus_sum, "P0-textbook", "Kümelenmiş (Bonus) — P0", "#6baed6", "//"),
        (core_sum, "P1-calibrated", "Grid (Çekirdek) — P1", "#d95f02", ""),
        (bonus_sum, "P1-calibrated", "Kümelenmiş (Bonus) — P1", "#fdae6b", "//"),
    ]
    offsets = [-1.5 * w, -0.5 * w, 0.5 * w, 1.5 * w]
    for (df_s, ml, lbl, col, hatch), off in zip(series, offsets):
        d_means = [float(df_s[(df_s["ap_placement"] == pl) & (df_s["model_label"] == ml)]["mean_delay_ms_mean"].iloc[0]) for pl in PLACEMENTS]
        d_cis = [float(df_s[(df_s["ap_placement"] == pl) & (df_s["model_label"] == ml)]["mean_delay_ms_ci95"].iloc[0]) for pl in PLACEMENTS]
        ax_l.bar(x + off, d_means, width=w, yerr=d_cis, capsize=3, color=col, hatch=hatch, edgecolor="#222222", linewidth=0.6, label=lbl)

        p_means = [float(df_s[(df_s["ap_placement"] == pl) & (df_s["model_label"] == ml)]["pdr_pct_mean"].iloc[0]) for pl in PLACEMENTS]
        p_cis = [float(df_s[(df_s["ap_placement"] == pl) & (df_s["model_label"] == ml)]["pdr_pct_ci95"].iloc[0]) for pl in PLACEMENTS]
        ax_r.bar(x + off, p_means, width=w, yerr=p_cis, capsize=2.5, color=col, hatch=hatch, edgecolor="#222222", linewidth=0.6)

    ax_l.set_xticks(x)
    ax_l.set_xticklabels([PLACEMENT_SHORT[p] for p in PLACEMENTS])
    ax_l.set_ylabel("Ortalama Gecikme (ms)")
    ax_l.set_title("Çekirdek (Grid) vs Bonus (Kümelenmiş): Ortalama Gecikme (Ort. ± %95 GA)")
    ax_l.set_ylim(0, 6.25)
    ax_l.legend(ncol=2, fontsize=7.6, loc="upper center", frameon=True, framealpha=0.95)

    ax_r.set_xticks(x)
    ax_r.set_xticklabels(["Merkez", "Kenar", "Köşe"])
    ax_r.set_ylabel("PDR (%)")
    ax_r.set_title("PDR (%) Karşılaştırması")
    ax_r.set_ylim(99.3, 100.08)

    fig.suptitle("İsteğe Bağlı Uzantı (Bonus): İkinci İstemci Yoğunluk Deseni (12 Doğu Kümesi + 4 Batı Seyrek STA)", y=0.985, fontsize=10.3, fontweight="bold")
    fig.savefig(fig_path, bbox_inches="tight")
    plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[1])
    ap.add_argument("--olcumler-zip", type=Path, default=Path("/home/zap/Projects/kablosuz/Ölçümler.zip"))
    args = ap.parse_args()

    proj = args.project_root.resolve()
    raw_dir = proj / "results/raw"
    sum_dir = proj / "results/summary"
    fig_dir = proj / "figures"
    sum_dir.mkdir(parents=True, exist_ok=True)
    fig_dir.mkdir(parents=True, exist_ok=True)

    core_raw = pd.read_csv(raw_dir / "P08_raw.csv")
    core_per_sta = pd.read_csv(raw_dir / "P08_per_sta_raw.csv")
    core_sum = summarize_aggregate(core_raw)
    core_per_sta_sum = summarize_per_sta(core_per_sta)
    core_per_sta_sum.to_csv(sum_dir / "P08_per_sta_summary.csv", index=False)

    bonus_raw = pd.read_csv(raw_dir / "P08_bonus_clustered_raw.csv")
    bonus_per_sta = pd.read_csv(raw_dir / "P08_bonus_clustered_per_sta.csv")
    bonus_sum = summarize_aggregate(bonus_raw)
    bonus_per_sta_sum = summarize_per_sta(bonus_per_sta)
    bonus_sum.to_csv(sum_dir / "P08_bonus_clustered_summary.csv", index=False)
    bonus_per_sta_sum.to_csv(sum_dir / "P08_bonus_clustered_per_sta_summary.csv", index=False)

    group_info = plot_fig1_calibration(args.olcumler_zip, fig_dir / "fig1_calibration_v2_groups.png")
    plot_grouped_bars(
        core_raw,
        core_sum,
        ("aggregate_throughput_mbps", "Toplam Throughput (Mbps)", "(a) AP Yerleşimine Göre Toplam Throughput"),
        ("jain_fairness", "Jain Adalet İndeksi (0–1)", "(b) AP Yerleşimine Göre Jain Adalet İndeksi"),
        fig_dir / "fig2_aggregate_throughput_fairness.png",
        "P08 Çekirdek Sonuçları: Toplam Throughput ve Jain Fairness (Ort. ± %95 Normal-Yaklaşım GA, N = 5)",
    )
    plot_grouped_bars(
        core_raw,
        core_sum,
        ("pdr_pct", "Paket Teslim Oranı — PDR (%)", "(a) AP Yerleşimine Göre PDR"),
        ("mean_delay_ms", "Ortalama Uçtan Uca Gecikme (ms)", "(b) AP Yerleşimine Göre Ortalama Gecikme"),
        fig_dir / "fig3_pdr_delay_comparison.png",
        "P08 Çekirdek Sonuçları: PDR ve Ortalama Gecikme (Ort. ± %95 Normal-Yaklaşım GA, N = 5)",
    )
    plot_spatial_maps(
        core_per_sta_sum,
        fig_dir / "fig4_spatial_performance_maps.png",
        "P08 Mekânsal Performans Haritaları — 20×12 m Örnek Oda (Gerçek BTÜ Kat Planı Değildir), 16 Sabit STA",
    )
    plot_distance_vs_kpi(core_per_sta_sum, fig_dir / "fig5_distance_vs_per_sta_kpi.png")
    plot_bonus_comparison(core_sum, bonus_sum, bonus_per_sta_sum, fig_dir / "fig6_bonus_density_pattern_comparison.png")

    digest = {
        "calibration_v2_groups": group_info,
        "core_summary": core_sum.to_dict(orient="records"),
        "bonus_clustered_summary": bonus_sum.to_dict(orient="records"),
        "spatial_stats_core": {},
        "spatial_stats_bonus": {},
    }
    for name, ps_df in [("spatial_stats_core", core_per_sta_sum), ("spatial_stats_bonus", bonus_per_sta_sum)]:
        for pl in PLACEMENTS:
            sub0 = ps_df[(ps_df["ap_placement"] == pl) & (ps_df["model_label"] == "P0-textbook")]
            sub1 = ps_df[(ps_df["ap_placement"] == pl) & (ps_df["model_label"] == "P1-calibrated")]
            digest[name][pl] = {
                "min_dist_3d_m": round(float(sub0["distance_3d_m"].min()), 3),
                "mean_dist_3d_m": round(float(sub0["distance_3d_m"].mean()), 3),
                "max_dist_3d_m": round(float(sub0["distance_3d_m"].max()), 3),
                "p0_rx_span_db": round(float(sub0["expected_rx_dbm"].max() - sub0["expected_rx_dbm"].min()), 2),
                "p1_rx_span_db": round(float(sub1["expected_rx_dbm"].max() - sub1["expected_rx_dbm"].min()), 2),
                "p0_min_rx_dbm": round(float(sub0["expected_rx_dbm"].min()), 2),
                "p1_min_rx_dbm": round(float(sub1["expected_rx_dbm"].min()), 2),
                "p0_delay_range_ms": [round(float(sub0["mean_delay_ms_mean"].min()), 3), round(float(sub0["mean_delay_ms_mean"].max()), 3)],
                "p1_delay_range_ms": [round(float(sub1["mean_delay_ms_mean"].min()), 3), round(float(sub1["mean_delay_ms_mean"].max()), 3)],
                "p0_corr_dist_delay": round(float(np.corrcoef(sub0["distance_3d_m"], sub0["mean_delay_ms_mean"])[0, 1]), 3),
                "p1_corr_dist_delay": round(float(np.corrcoef(sub1["distance_3d_m"], sub1["mean_delay_ms_mean"])[0, 1]), 3),
            }

    digest_path = sum_dir / "P08_analysis_digest.json"
    digest_path.write_text(json.dumps(digest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("ANALYSIS COMPLETE ->", digest_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
