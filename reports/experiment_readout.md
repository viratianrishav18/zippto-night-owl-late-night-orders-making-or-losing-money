# Zippto Night Owl — Randomized Experiment Readout

**Design:** User-level randomized A/B test (`free_delivery`: ₹0 night fee vs `control`: ₹25 night fee; both pay ₹15 daytime fee). Launched **28 Sep 2026** (Weeks 9–16, 56 days). **Intention-to-Treat (ITT)** population: all **42,000** assigned customers (21,098 treatment, 20,902 control).

## 1. Randomization, Integrity & Balance Checks

- **Assignment integrity:** 42,000 rows, 42,000 distinct users, 1 assignment date (`2026-09-28`), 0 missing customers.
- **Fee compliance:** 0 treatment violations, 0 control violations, 0 daytime violations (**100.0% perfect compliance**).
- **Sample Ratio Mismatch (SRM):** 21,098 treatment (50.233%) vs 20,902 control → $\chi^2=0.9147$, $p=0.3389$ (**PASS** — no SRM).
- **City balance:** $\chi^2=2.4062$, $p=0.4925$ (**PASS**).

| Pre-Experiment Covariate | Free Delivery | Control | Diff | Welch p-value | Balanced? |
|---|---:|---:|---:|---:|---|
| Account tenure at launch (days) | 253.62 | 256.57 | -2.95 | 0.0088 | Check |
| Pre-launch orders (W1-W8) | 3.41 | 3.41 | -0.01 | 0.8257 | Yes |
| Pre-launch GMV (INR, W1-W8) | 1961.78 | 1972.91 | -11.13 | 0.5337 | Yes |
| Pre-launch CM (INR, W1-W8) | 331.40 | 333.57 | -2.17 | 0.4845 | Yes |

## 2. Primary & Secondary ITT Outcomes (n = 42,000 Assigned Users)

| Metric | Free Delivery | Control | Diff (95% CI) | % Lift | p-value | Sig (α=0.05) |
|---|---:|---:|---:|---:|---:|---|
| **Night orders per assigned user (W9-W16)** | **0.7467** | **0.6501** | **+0.0966** ([+0.0676, +0.1265]) | **+14.85%** | 1.661e-10 | Yes |
| Night GMV per assigned user (INR) | 355.0855 | 308.5141 | +46.5714 ([+32.103, +61.325]) | +15.10% | 3.473e-10 | Yes |
| Night net revenue per assigned user (INR) | 76.3569 | 82.5568 | -6.1999 ([-9.612, -2.686]) | -7.51% | 4.613e-04 | Yes |
| Night variable CM per assigned user (excl. store fixed cost) | 27.8211 | 40.2984 | -12.4774 ([-14.126, -10.773]) | -30.96% | 5.503e-48 | Yes |
| Night full CM per assigned user (incl. allocated store cost) | -24.5768 | -5.4058 | -19.1711 ([-20.511, -17.854]) | +354.64% | 4.881e-174 | Yes |
| Day orders per assigned user (W9-W16) | 3.4539 | 3.4213 | +0.0326 ([-0.026, +0.091]) | +0.95% | 2.752e-01 | No |
| Total orders (night+day) per assigned user (W9-W16) | 4.2006 | 4.0714 | +0.1292 ([+0.064, +0.195]) | +3.17% | 1.155e-04 | Yes |
| Total variable CM (night+day) per assigned user (INR) | 364.3706 | 371.8357 | -7.4650 ([-13.868, -0.877]) | -2.01% | 2.035e-02 | Yes |
| Total full CM (night+day) per assigned user (INR) | 311.9727 | 326.1314 | -14.1587 ([-20.528, -7.747]) | -4.34% | 8.428e-06 | Yes |
| Night conversion rate (% users with >=1 night order) | 21.53% | 21.18% | +0.35 pp ([-0.43, +1.14]) | +1.67% | 0.3773 | No |
| Night repeat-user share (% assigned users with >=2 night orders) | 18.97% | 17.63% | +1.34 pp ([+0.60, +2.08]) | +7.59% | 0.0004 | Yes |

## 3. Order-Level Unit Economics (User-Clustered Standard Errors)

| Metric | Free Delivery | Control | Diff | Clustered SE | p-value |
|---|---:|---:|---:|---:|---:|
| Night AOV (GMV per night order, user-clustered SE) | ₹475.54 | ₹474.54 | ₹+0.99 | ₹2.65 | 7.081e-01 |
| Night variable CM per order (excl. store cost, user-clustered SE) | ₹37.26 | ₹61.99 | ₹-24.73 | ₹0.58 | 0.000e+00 |
| Night full CM per order (incl. store cost, user-clustered SE) | ₹-32.91 | ₹-8.31 | ₹-24.60 | ₹0.80 | 6.642e-207 |

## 4. Weekly Treatment Effects & Novelty Check (Weeks 9–16)

| Cal Week | Night Orders/User (Treat) | Control | % Lift | p-value | Conv % (Treat vs Ctrl) | Var CM/User Diff (INR) |
|---|---:|---:|---:|---:|---:|---:|
| W9 (PL W1) | 0.1084 | 0.0794 | +36.57% | 5.608e-17 | 8.57% vs 6.61% | ₹-0.77 |
| W10 (PL W2) | 0.1003 | 0.0789 | +27.19% | 1.307e-10 | 8.14% vs 6.75% | ₹-1.18 |
| W11 (PL W3) | 0.0954 | 0.0851 | +12.05% | 2.333e-03 | 7.67% vs 7.09% | ₹-1.76 |
| W12 (PL W4) | 0.0904 | 0.0790 | +14.42% | 3.788e-04 | 7.48% vs 6.75% | ₹-1.50 |
| W13 (PL W5) | 0.0883 | 0.0801 | +10.19% | 1.123e-02 | 7.31% vs 6.78% | ₹-1.65 |
| W14 (PL W6) | 0.0917 | 0.0815 | +12.51% | 1.745e-03 | 7.54% vs 6.89% | ₹-1.63 |
| W15 (PL W7) | 0.0880 | 0.0819 | +7.47% | 6.195e-02 | 7.19% vs 6.77% | ₹-1.83 |
| W16 (PL W8) | 0.0842 | 0.0843 | -0.03% | 9.940e-01 | 6.92% vs 7.17% | ₹-2.17 |

- **Linear interaction test (`treat × week_idx`, user-clustered):** slope = `-0.00337` orders/user/week ($p=0.0000$).
- **Early post-launch (W9–W12) lift:** **+22.37%** ($p=2.251e-16$).
- **Late post-launch (W13–W16) lift:** **+7.46%** ($p=3.577e-03$).

## 5. City-Level Heterogeneous Effects

| City | n (Treat / Ctrl) | Orders/User (Treat / Ctrl) | Lift % | p-value | Var CM/User Diff (INR) | p-value |
|---|---:|---:|---:|---:|---:|---:|
| Bengaluru | 7,255 / 7,119 | 0.7359 / 0.6646 | +10.74% | 5.675e-03 | ₹-12.85 | 0.0000 |
| Gurugram | 3,729 / 3,798 | 0.7654 / 0.6280 | +21.88% | 1.462e-04 | ₹-10.43 | 0.0000 |
| Hyderabad | 3,727 / 3,731 | 0.7124 / 0.6449 | +10.47% | 5.577e-02 | ₹-14.23 | 0.0000 |
| Mumbai | 6,387 / 6,254 | 0.7681 / 0.6503 | +18.12% | 2.051e-05 | ₹-12.26 | 0.0000 |
