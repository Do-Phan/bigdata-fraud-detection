# ==============================================================================
# Kiểm định thống kê & Trực quan hóa bằng R — Bài tiểu luận cuối kỳ Big Data
# HUFLIT — Lớp IT252BIDA_10_2026 — GVHD: TS. Võ Thị Hồng Tuyết
# Tham số tùy chọn: Rscript statistical_analysis.R <exports_dir> <figures_dir>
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

audit_path <- file.path(exports_dir, "repair_audit_sample.csv")
comp_path  <- file.path(exports_dir, "model_comparison.csv")

if (!file.exists(audit_path)) {
  stop(paste("Chưa tìm thấy", audit_path, "- Hãy chạy Notebook 02 trước."))
}

df <- read.csv(audit_path, stringsAsFactors = FALSE)
df$isFraudLabel <- factor(ifelse(df$isFraud == 1, "Fraud", "Legitimate"))

# 1. Thống kê mô tả theo ProductCD
desc_summary <- df %>%
  group_by(ProductCD) %>%
  summarise(
    n_tx = n(),
    fraud_rate = mean(isFraud, na.rm = TRUE),
    mean_amt = mean(TransactionAmt, na.rm = TRUE),
    median_amt = median(TransactionAmt, na.rm = TRUE),
    mean_missing = mean(missing_count, na.rm = TRUE),
    .groups = "drop"
  )
write.csv(desc_summary, file.path(exports_dir, "r_descriptive_by_product.csv"), row.names = FALSE)
print(desc_summary)

# 2. Kiểm định giả thuyết (Mann-Whitney U, Chi-square, Kolmogorov-Smirnov)
mw_amt <- wilcox.test(TransactionAmt_repaired ~ isFraud, data = df)
mw_mis <- wilcox.test(missing_count ~ isFraud, data = df)
chi_prod <- chisq.test(table(df$ProductCD, df$isFraud))
chi_dev <- chisq.test(table(df$DeviceType, df$isFraud))
ks_amt <- suppressWarnings(ks.test(df$TransactionAmt, df$TransactionAmt_repaired))

test_names <- c(
  "Mann-Whitney U (TransactionAmt_repaired vs isFraud)",
  "Mann-Whitney U (missing_count vs isFraud)",
  "Chi-square (ProductCD vs isFraud)",
  "Chi-square (DeviceType vs isFraud)",
  "Kolmogorov-Smirnov (Raw vs Repaired TransactionAmt)"
)
stats_vals <- c(
  unname(mw_amt$statistic),
  unname(mw_mis$statistic),
  unname(chi_prod$statistic),
  unname(chi_dev$statistic),
  unname(ks_amt$statistic)
)
p_vals <- c(
  mw_amt$p.value,
  mw_mis$p.value,
  chi_prod$p.value,
  chi_dev$p.value,
  ks_amt$p.value
)

# Bổ sung KS-test cho card2, addr1, dist1 nếu có cột *_raw và *_repaired
for (col in c("card2", "addr1", "dist1")) {
  raw_c <- paste0(col, "_raw")
  rep_c <- paste0(col, "_repaired")
  if (raw_c %in% names(df) && rep_c %in% names(df)) {
    v_raw <- df[[raw_c]][!is.na(df[[raw_c]])]
    v_rep <- df[[rep_c]][!is.na(df[[rep_c]])]
    if (length(v_raw) > 10 && length(v_rep) > 10) {
      ks_c <- suppressWarnings(ks.test(v_raw, v_rep))
      test_names <- c(test_names, paste0("Kolmogorov-Smirnov (Raw vs Repaired ", col, ")"))
      stats_vals <- c(stats_vals, unname(ks_c$statistic))
      p_vals <- c(p_vals, ks_c$p.value)
    }
  }
}

tests_tbl <- data.frame(
  test_name = test_names,
  statistic = stats_vals,
  p_value = p_vals
)
write.csv(tests_tbl, file.path(exports_dir, "r_statistical_tests.csv"), row.names = FALSE)
print(tests_tbl)

# 3. Biểu đồ ggplot2 xuất vào figures_dir (tiêu đề xuống dòng tránh tràn lề)
base_theme <- theme_minimal(base_size = 11) +
  theme(
    plot.title = element_text(size = 11.5, face = "bold", hjust = 0.5, margin = margin(b = 8)),
    plot.margin = margin(10, 14, 10, 10)
  )

p1_long <- rbind(
  data.frame(ProductCD = desc_summary$ProductCD, metric = "Tỷ lệ gian lận (%)", value = desc_summary$fraud_rate * 100),
  data.frame(ProductCD = desc_summary$ProductCD, metric = "Số trường khuyết trung bình", value = desc_summary$mean_missing)
)
p1_long$ProductCD <- factor(p1_long$ProductCD, levels = desc_summary$ProductCD[order(-desc_summary$fraud_rate)])
p1 <- ggplot(p1_long, aes(x = ProductCD, y = value, fill = metric)) +
  geom_col(width = 0.62, show.legend = FALSE) +
  geom_text(aes(label = sprintf("%.2f", value)), vjust = -0.4, size = 3.3) +
  facet_wrap(~metric, scales = "free_y") +
  scale_fill_manual(values = c("Tỷ lệ gian lận (%)" = "#2b5c8f", "Số trường khuyết trung bình" = "#2a9d8f")) +
  scale_y_continuous(expand = expansion(mult = c(0, 0.16))) +
  labs(
    title = "Tỷ lệ gian lận và số trường khuyết trung bình theo ProductCD\n(Mẫu kiểm toán R, n = 58.963)",
    x = "Nhóm sản phẩm (ProductCD)",
    y = NULL
  ) +
  base_theme
ggsave(file.path(figures_dir, "fig_missing_and_fraud_by_product.png"), p1, width = 8.4, height = 4.3, dpi = 300)

df_plot <- df %>% filter(TransactionAmt > 0, TransactionAmt_repaired > 0)
p2 <- ggplot(df_plot) +
  geom_density(aes(x = log10(TransactionAmt_repaired), fill = isFraudLabel, color = isFraudLabel),
               alpha = 0.35, linewidth = 0.9) +
  geom_density(aes(x = log10(TransactionAmt), group = isFraudLabel),
               color = "#222222", linetype = "dashed", linewidth = 0.6) +
  scale_fill_manual(values = c("Legitimate" = "#2a9d8f", "Fraud" = "#e63946")) +
  scale_color_manual(values = c("Legitimate" = "#2a9d8f", "Fraud" = "#e63946")) +
  labs(
    title = "Phân phối log10(TransactionAmt) trước (nét đứt) và sau Data Repair\ntheo nhãn gian lận (KS D = 0.00095, p = 1.0000)",
    x = "log10(TransactionAmt)",
    y = "Mật độ xác suất",
    fill = "Nhãn",
    color = "Nhãn"
  ) +
  base_theme
ggsave(file.path(figures_dir, "fig_amt_distribution_repair.png"), p2, width = 8.2, height = 4.4, dpi = 300)

if (file.exists(comp_path)) {
  comp_df <- read.csv(comp_path, stringsAsFactors = FALSE)
  p3 <- ggplot(comp_df, aes(x = model, y = pr_auc, fill = mode)) +
    geom_col(position = position_dodge(width = 0.72), width = 0.64) +
    geom_text(
      aes(label = sprintf("%.4f", pr_auc)),
      position = position_dodge(width = 0.72),
      vjust = -0.35,
      size = 3.0
    ) +
    scale_fill_manual(values = c("Raw/Naive" = "#8d99ae", "Repaired" = "#1d3557")) +
    scale_y_continuous(expand = expansion(mult = c(0, 0.14))) +
    labs(
      title = "So sánh PR-AUC giữa dữ liệu Raw/Naive và Repaired\ntrên 4 mô hình phân lớp",
      x = "Mô hình",
      y = "PR-AUC",
      fill = "Dữ liệu"
    ) +
    base_theme
  ggsave(file.path(figures_dir, "fig_model_benchmark.png"), p3, width = 8.2, height = 4.6, dpi = 300)
}

cat("Hoàn tất kiểm định R và xuất biểu đồ vào", figures_dir, "\n")
