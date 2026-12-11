"""Train the improved model, compare it with the first models and save it for the app.

The improved model is the tuned Gradient Boosting from the modelling notebook, given more
information: the exact location (latitude and longitude) and nearby prices, overall and per
guest (see rent_analyzer/neighbours.py). Everything else is the same, including the five folds.

Run from the project folder:  python scripts/train_improved.py
"""
import json
import sys
from datetime import date
from pathlib import Path

import joblib
import matplotlib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import KFold, cross_val_predict, cross_validate
from sklearn.pipeline import Pipeline

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rent_analyzer.neighbours import MODEL_COLUMNS, build_improved_preprocessor  # noqa: E402
from rent_analyzer.preprocess import ALL_FEATURES, TARGET  # noqa: E402

# The tuned settings from the modelling notebook, trained for longer (1500 trees, no early stop)
SETTINGS = dict(learning_rate=0.03, max_iter=1500, max_leaf_nodes=127, min_samples_leaf=50,
                l2_regularization=1.0, early_stopping=False)
WITHIN = 0.25  # "accuracy": share of estimates within 25% of the real price
PROCESSED, MODELS, FIGURES = ROOT / "data" / "processed", ROOT / "models", ROOT / "reports" / "figures"


def improved_model():
    gb = HistGradientBoostingRegressor(random_state=42, **SETTINGS)
    return Pipeline([("prep", build_improved_preprocessor()), ("model", gb)])


def test_scores(log_pred, log_true):
    pred, true = np.expm1(log_pred), np.expm1(log_true)
    relative = np.abs(pred - true) / true
    return {"MAE £": round(mean_absolute_error(true, pred), 3),
            "RMSE £": round(float(np.sqrt(mean_squared_error(true, pred))), 3),
            "R² (£)": round(r2_score(true, pred), 3), "R² (log)": round(r2_score(log_true, log_pred), 3),
            "Median error %": round(float(np.median(relative) * 100), 3),
            "Within 25% %": round(float(np.mean(relative <= WITHIN) * 100), 1)}


train, test = pd.read_csv(PROCESSED / "train.csv"), pd.read_csv(PROCESSED / "test.csv")
X, y = train[MODEL_COLUMNS], train[TARGET]
folds = KFold(5, shuffle=True, random_state=42)

# Cross validation, with exactly the same five folds as the first three models
cv = cross_validate(improved_model(), X, y, cv=folds, return_train_score=True, n_jobs=5,
                    scoring={"r2": "r2", "rmse": "neg_root_mean_squared_error"})
out_of_fold = cross_val_predict(improved_model(), X, y, cv=folds, n_jobs=5)
cv_row = {"Model": "Improved Gradient Boosting",
          "MAE £": round(mean_absolute_error(np.expm1(y), np.expm1(out_of_fold)), 3),
          "R² (log)": round(cv["test_r2"].mean(), 3), "R² (log, std)": round(cv["test_r2"].std(), 3),
          "Train log RMSE": round(-cv["train_rmse"].mean(), 3),
          "Validation log RMSE": round(-cv["test_rmse"].mean(), 3)}
cv_row["Overfitting gap"] = round(cv_row["Validation log RMSE"] - cv_row["Train log RMSE"], 3)

# The fair band is the middle half of the model's own out of fold errors, as before
ratio = np.expm1(y) / np.expm1(out_of_fold)
lower, upper = (round(float(q), 3) for q in np.quantile(ratio, [0.25, 0.75]))

# Test set: the old model first (before it is replaced), then the improved one
old = joblib.load(MODELS / "price_model.joblib")
old_test = test_scores(old.predict(test[ALL_FEATURES]), test[TARGET])
model = improved_model().fit(X, y)
new_test = test_scores(model.predict(test[MODEL_COLUMNS]), test[TARGET])

results = pd.DataFrame([{"Set": "Cross validation", **cv_row},
                        {"Set": "Test", "Model": "Gradient Boosting (first model)", **old_test},
                        {"Set": "Test", "Model": "Improved Gradient Boosting", **new_test}])
results.to_csv(PROCESSED / "improved_results.csv", index=False)
print(results.T.to_string(), f"\nFair band: {lower} to {upper}")

# Figure 16: every model side by side, cross validation and test set
cv_old = pd.read_csv(PROCESSED / "cv_results.csv").set_index("Model")["R² (log)"]
test_old = pd.read_csv(PROCESSED / "test_results.csv").set_index("Model")["R² (log)"]
names = ["Ridge", "Random Forest", "Gradient Boosting", "Improved Gradient Boosting"]
cv_values = [cv_old["Ridge"], cv_old["Random Forest"], cv_old["Gradient Boosting"], cv_row["R² (log)"]]
test_values = [test_old["Ridge"], test_old["Random Forest"], test_old["Gradient Boosting"], new_test["R² (log)"]]
fig, ax = plt.subplots(figsize=(9, 4.5))
x = np.arange(len(names))
for offset, values, label, colour in [(-0.2, cv_values, "Cross validation", "#4c72b0"),
                                      (0.2, test_values, "Test set", "#dd8452")]:
    bars = ax.bar(x + offset, values, 0.38, label=label, color=colour)
    ax.bar_label(bars, fmt="%.3f", fontsize=8, padding=2)
ax.axhline(0.8, color="#555", linestyle="--", linewidth=1, label="0.80")
ax.set_xticks(x, names)
ax.set_ylim(0.6, 0.9)
ax.set_ylabel("R² (log price)")
ax.set_title("Figure 16: All models compared (higher is better)")
ax.legend(loc="upper left", fontsize=8)
fig.tight_layout()
fig.savefig(FIGURES / "fig16_model_comparison.png", dpi=150)

# Save the improved model and update the model card the app reads
joblib.dump(model, MODELS / "price_model.joblib", compress=3)
card = json.loads((MODELS / "model_card.json").read_text())
card.update({"model_name": "Improved Gradient Boosting", "version": "2.0.0",
             "trained_on": date.today().isoformat(), "features": MODEL_COLUMNS,
             "cross_validation": cv_row, "test_set": new_test,
             "fair_band": {**card["fair_band"], "lower_factor": lower, "upper_factor": upper}})
card["settings"] = {**card.get("settings", {}), **SETTINGS, "neighbours": 20}
(MODELS / "model_card.json").write_text(json.dumps(card, indent=2, ensure_ascii=False))
print("Saved the improved model and model card")
