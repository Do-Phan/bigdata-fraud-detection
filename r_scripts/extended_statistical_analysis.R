# ==============================================================================
# Phân tích thống kê R mở rộng & Xuất 6 biểu đồ chuyên sâu (300 DPI)
# Tham số: Rscript extended_statistical_analysis.R <exports_dir> <figures_dir>
# ==============================================================================

args <- commandArgs(trailingOnly = TRUE)
exports_dir <- if (length(args) >= 1) args[1] else "exports"
figures_dir <- if (length(args) >= 2) args[2] else "report/figures"

suppressPackageStartupMessages({
  library(dplyr)
  library(ggplot2)
})

dir.create(exports_dir, showWarnings = FALSE, recursive = TRUE)
dir.create(figures_dir, showWarnings = FALSE, recursive = TRUE)

cramers_v <- function(tbl) {
  chi <- suppressWarnings(chisq.test(tbl))
  n <- sum(tbl)
  k <- min(nrow(tbl) - 1, ncol(tbl) - 1)
  if (k <= 0 || n <= 0) return(list(chi = 0, p = 1, v = 0))
  v <- sqrt(unname(chi$statistic) / (n * k))
  list(chi = unname(chi$statistic), p = chi$p.value, v = v)
}

# 1. Kiểm định Kruskal-Wallis, Cramér's V & Ma trận Spearman từ repair_audit_sample.csv
audit_path <- file.path(exports_dir, "repair_audit_sample.csv")
if (file.exists(audit_path)) {
  df <- read.csv(audit_path, stringsAsFactors = FALSE)
  kw_prod <- kruskal.test(TransactionAmt_repaired ~ factor(ProductCD), data = df)
  cv_prod <- cramers_v(table(df$ProductCD, df$isFraud))
  cv_dev  <- cramers_v(table(df$DeviceType, df$isFraud))
  cv_card <- cramers_v(table(df$card4, df$isFraud))

  ext_tbl <- data.frame(
    test_name = c(
      "Kruskal-Wallis H (TransactionAmt_repaired ~ ProductCD)",
      "Cramer's V (ProductCD vs isFraud)",
      "Cramer's V (DeviceType vs isFraud)",
      "Cramer's V (card4 vs isFraud)"
    ),
    statistic = c(unname(kw_prod$statistic), cv_prod$chi, cv_dev$chi, cv_card$chi),
    effect_size = c(NA, cv_prod$v, cv_dev$v, cv_card$v),
    p_value = c(kw_prod$p.value, cv_prod$p, cv_dev$p, cv_card$p)
  )
  write.csv(ext_tbl, file.path(exports_dir, "r_extended_tests.csv"), row.names = FALSE)
  print(ext_tbl)

  # Ma trận tương quan hạng Spearman
  num_cols <- intersect(
    c("isFraud", "TransactionAmt_repaired", "missing_count", "card2_repaired", "addr1_repaired", "dist1_repaired"),
    names(df)
  )
  if (length(num_cols) >= 3) {
    cor_mat <- cor(df[, num_cols], use = "pairwise.complete.obs", method = "spearman")
    write.csv(as.data.frame(cor_mat), file.path(exports_dir, "r_spearman_corr.csv"), row.names = TRUE)

    cor_long <- as.data.frame(as.table(cor_mat))
    names(cor_long) <- c("Var1", "Var2", "Rho")
    p_cor <- ggplot(cor_long, aes(x = Var1, y = Var2, fill = Rho)) +
      geom_tile(color = "white") +
      geom_text(aes(label = sprintf("%.2f", Rho)), size = 3.3) +
      scale_fill_gradient2(low = "#2166ac", mid = "#f7f7f7", high = "#b2182b", midpoint = 0, limits = c(-1, 1)) +
      labs(
        title = "Ma trận tương quan hạng Spearman giữa các biến\nsau Data Repair (n = 58.963)",
        x = "", y = ""
      ) +
      theme_minimal(base_size = 11) +
      theme(
        plot.title = element_text(size = 11.5, face = "bold", hjust = 0.5, margin = margin(b = 8)),
        axis.text.x = element_text(angle = 25, hjust = 1),
        plot.margin = margin(10, 14, 10, 10)
      )
    ggsave(file.path(figures_dir, "fig_spearman_heatmap.png"), p_cor, width = 7.8, height = 5.4, dpi = 300)
  }
}

# 2. Biểu đồ Ablation M0 -> M5 (nhãn trục X 2 dòng không chồng lấn)
abl_path <- file.path(exports_dir, "ablation_results.csv")
if (file.exists(abl_path)) {
  abl <- read.csv(abl_path, stringsAsFactors = FALSE)
  step_labels <- c(
    "M0: Raw/Naive" = "M0:\nRaw/Naive",
    "M1: +Dedup & Canonical" = "M1:\n+Dedup &\nCanonical",
    "M2: +Outlier & Range" = "M2:\n+Outlier &\nRange",
    "M3: +Group Impute" = "M3:\n+Group\nImpute",
    "M4: +missing_count" = "M4:\n+missing_\ncount",
    "M5: +Missing Indicators" = "M5:\n+Missing\nIndicators"
  )
  abl$step_short <- factor(step_labels[abl$step], levels = unname(step_labels))
  p_abl <- ggplot(abl, aes(x = step_short, y = pr_auc, color = model, group = model)) +
    geom_line(linewidth = 1.15) +
    geom_point(size = 2.8) +
    geom_text(aes(label = sprintf("%.4f", pr_auc)), vjust = -0.85, size = 3.0, show.legend = FALSE) +
    scale_y_continuous(expand = expansion(mult = c(0.08, 0.14))) +
    labs(
      title = "Nghiên cứu lược bỏ (Ablation M0 -> M5):\nTác động từng bước sửa dữ liệu lên PR-AUC",
      x = "Cấu hình dữ liệu (M0 đến M5)",
      y = "PR-AUC",
      color = "Mô hình"
    ) +
    theme_minimal(base_size = 11) +
    theme(
      plot.title = element_text(size = 11.5, face = "bold", hjust = 0.5, margin = margin(b = 8)),
      axis.text.x = element_text(size = 9.5, lineheight = 0.95),
      plot.margin = margin(10, 14, 10, 10)
    )
  ggsave(file.path(figures_dir, "fig_ablation_m0_m5.png"), p_abl, width = 8.4, height = 4.8, dpi = 300)
}

# 3. Đường cong Precision-Recall của 5 mô hình
roc_path <- file.path(exports_dir, "roc_pr_curves.csv")
if (file.exists(roc_path)) {
  rc <- read.csv(roc_path, stringsAsFactors = FALSE)
  p_pr <- ggplot(rc, aes(x = recall, y = precision, color = model)) +
    geom_line(linewidth = 1.05) +
    labs(
      title = "Đường cong Precision-Recall của 5 mô hình\ntrên tập dữ liệu M5",
      x = "Recall",
      y = "Precision",
      color = "Mô hình"
    ) +
    theme_minimal(base_size = 11) +
    theme(
      plot.title = element_text(size = 11.5, face = "bold", hjust = 0.5, margin = margin(b = 8)),
      plot.margin = margin(10, 14, 10, 10)
    )
  ggsave(file.path(figures_dir, "fig_roc_pr_5models.png"), p_pr, width = 8.0, height = 4.8, dpi = 300)
}

# 4. Phân tích ngưỡng & chi phí vận hành (Cost-Sensitive)
tc_path <- file.path(exports_dir, "threshold_cost_analysis.csv")
if (file.exists(tc_path)) {
  tc <- read.csv(tc_path, stringsAsFactors = FALSE)
  p_tc <- ggplot(tc, aes(x = threshold)) +
    geom_line(aes(y = f1, color = "F1-score"), linewidth = 1.15) +
    geom_line(aes(y = normalized_cost, color = "Chi phí chuẩn hóa"), linewidth = 1.15, linetype = "dashed") +
    geom_vline(xintercept = 0.05, linetype = "dotted", color = "#e63946", linewidth = 0.8) +
    geom_vline(xintercept = 0.225, linetype = "dotted", color = "#1d3557", linewidth = 0.8) +
    scale_color_manual(values = c("F1-score" = "#1d3557", "Chi phí chuẩn hóa" = "#e63946")) +
    labs(
      title = "Tối ưu ngưỡng quyết định theo F1-score và chi phí vận hành\n(C_FN = 150, C_FP = 5)",
      x = "Ngưỡng xác suất (Threshold)",
      y = "Giá trị (0 - 1)",
      color = "Chỉ số"
    ) +
    theme_minimal(base_size = 11) +
    theme(
      plot.title = element_text(size = 11.5, face = "bold", hjust = 0.5, margin = margin(b = 8)),
      plot.margin = margin(10, 14, 10, 10)
    )
  ggsave(file.path(figures_dir, "fig_threshold_cost.png"), p_tc, width = 8.2, height = 4.6, dpi = 300)
}

# 5. Top 15 đặc trưng quan trọng nhất
fi_path <- file.path(exports_dir, "feature_importance_top20.csv")
if (file.exists(fi_path)) {
  fi <- read.csv(fi_path, stringsAsFactors = FALSE) %>% head(15)
  p_fi <- ggplot(fi, aes(x = reorder(feature, importance), y = importance)) +
    geom_col(fill = "#2a9d8f", width = 0.7) +
    coord_flip() +
    scale_y_continuous(expand = expansion(mult = c(0, 0.12))) +
    labs(
      title = "Top 15 đặc trưng quan trọng nhất\n(LightGBM Gain)",
      x = "Đặc trưng",
      y = "Độ quan trọng (Gain)"
    ) +
    theme_minimal(base_size = 11) +
    theme(
      plot.title = element_text(size = 11.5, face = "bold", hjust = 0.5, margin = margin(b = 8)),
      plot.margin = margin(10, 14, 10, 10)
    )
  ggsave(file.path(figures_dir, "fig_feature_importance.png"), p_fi, width = 8.0, height = 5.0, dpi = 300)
}

# 6. Benchmark khả năng mở rộng (Spark Shuffle Partitions)
sp_path <- file.path(exports_dir, "spark_partitions_benchmark.csv")
if (file.exists(sp_path)) {
  sp <- read.csv(sp_path, stringsAsFactors = FALSE)
  p_sp <- ggplot(sp, aes(x = factor(partitions), y = runtime_sec, group = 1)) +
    geom_col(fill = "#457b9d", width = 0.55) +
    geom_text(aes(label = sprintf("%.3fs", runtime_sec)), vjust = -0.4, size = 3.6) +
    scale_y_continuous(expand = expansion(mult = c(0, 0.16))) +
    labs(
      title = "Ảnh hưởng của spark.sql.shuffle.partitions\nlên thời gian xử lý 590.540 bản ghi",
      x = "Số lượng shuffle partitions",
      y = "Thời gian thực thi (giây)"
    ) +
    theme_minimal(base_size = 11) +
    theme(
      plot.title = element_text(size = 11.5, face = "bold", hjust = 0.5, margin = margin(b = 8)),
      plot.margin = margin(10, 14, 10, 10)
    )
  ggsave(file.path(figures_dir, "fig_scalability_partitions.png"), p_sp, width = 7.8, height = 4.5, dpi = 300)
}

cat("Hoàn tất phân tích R mở rộng và xuất biểu đồ vào", figures_dir, "\n")
