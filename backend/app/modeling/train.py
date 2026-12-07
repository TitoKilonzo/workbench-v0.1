"""Regression, classification and clustering with cross-validation and SHAP."""

import io
from dataclasses import dataclass
from typing import Any, Literal

import joblib
import numpy as np
import pandas as pd
import polars as pl
import shap
from lightgbm import LGBMClassifier, LGBMRegressor
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import davies_bouldin_score, silhouette_score
from sklearn.model_selection import KFold, StratifiedKFold, cross_validate
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from app.core.serialize import clean

Task = Literal["regression", "classification", "clustering"]
MAX_ROWS = 200_000
SHAP_ROWS = 500
SEED = 42
ALGORITHMS = {
    "regression": ("baseline", "linear", "random_forest", "lightgbm"),
    "classification": ("baseline", "linear", "random_forest", "lightgbm"),
    "clustering": ("kmeans",),
}


class ModelError(Exception):
    """The data or settings are not suitable for training."""


@dataclass
class Trained:
    algorithm: str
    report: dict[str, Any]
    artifact: bytes


def _kinds(frame: pl.DataFrame, features: list[str]) -> dict[str, str]:
    kinds: dict[str, str] = {}
    for name in features:
        if name not in frame.columns:
            raise ModelError(f"missing column: {name}")
        dtype = frame[name].dtype
        if dtype.is_temporal():
            raise ModelError(f"{name} is a date; derive a numeric column from it first")
        kinds[name] = "numeric" if dtype.is_numeric() else "categorical"
    return kinds


def _matrix(frame: pl.DataFrame, kinds: dict[str, str]) -> pd.DataFrame:
    columns: dict[str, Any] = {}
    for name, kind in kinds.items():
        if name not in frame.columns:
            raise ModelError(f"missing column: {name}")
        if kind == "numeric":
            values = frame[name].cast(pl.Float64, strict=False).to_numpy().astype(float)
            columns[name] = np.where(np.isfinite(values), values, np.nan)
        else:
            text = frame[name].cast(pl.String).fill_null("(missing)")
            columns[name] = np.array(text.to_list(), dtype=object)
    return pd.DataFrame(columns)


def _preprocessor(kinds: dict[str, str]) -> ColumnTransformer:
    # One transformer per column, so output positions map back to source columns.
    parts = []
    for i, (name, kind) in enumerate(kinds.items()):
        if kind == "numeric":
            step: Any = Pipeline([
                ("impute", SimpleImputer(strategy="median", keep_empty_features=True)),
                ("scale", StandardScaler())])
        else:
            step = OneHotEncoder(handle_unknown="infrequent_if_exist", max_categories=30,
                                 sparse_output=False)
        parts.append((f"c{i}", step, [name]))
    return ColumnTransformer(parts)


def _estimator(task: str, algorithm: str) -> Any:
    regression = task == "regression"
    if algorithm == "baseline":
        return DummyRegressor() if regression else DummyClassifier(strategy="prior")
    if algorithm == "linear":
        return Ridge() if regression else LogisticRegression(max_iter=2000)
    if algorithm == "random_forest":
        forest = RandomForestRegressor if regression else RandomForestClassifier
        return forest(n_estimators=100, max_depth=12, random_state=SEED, n_jobs=2)
    booster = LGBMRegressor if regression else LGBMClassifier
    return booster(n_estimators=200, random_state=SEED, n_jobs=2, verbose=-1)


def _importance(model: Pipeline, algorithm: str, x: pd.DataFrame,
                kinds: dict[str, str]) -> list[dict[str, Any]]:
    if algorithm == "baseline":
        return []
    prepare: ColumnTransformer = model.named_steps["prepare"]
    estimator = model.named_steps["model"]
    sample = x.sample(min(len(x), SHAP_ROWS), random_state=SEED)
    matrix = np.asarray(prepare.transform(sample))
    if algorithm == "linear":
        explainer: Any = shap.LinearExplainer(estimator, matrix)
    else:
        explainer = shap.TreeExplainer(estimator)
        matrix = matrix[:200] if algorithm == "random_forest" else matrix
    values = explainer.shap_values(matrix)
    stacked = np.stack(values, axis=-1) if isinstance(values, list) else np.asarray(values)
    magnitude = np.abs(stacked)
    # Average over rows, and over classes when there is one set of values per class.
    per_output = magnitude.mean(axis=0)
    if per_output.ndim == 2:
        per_output = per_output.mean(axis=1)
    result = [
        {"feature": name, "importance": float(per_output[prepare.output_indices_[f"c{i}"]].sum())}
        for i, name in enumerate(kinds)
    ]
    return sorted(result, key=lambda item: float(str(item["importance"])), reverse=True)


def _supervised(frame: pl.DataFrame, task: Task, target: str, kinds: dict[str, str],
                algorithm: str) -> tuple[str, dict[str, Any], Pipeline]:
    frame = frame.drop_nulls([target])
    x = _matrix(frame, kinds)
    if task == "regression":
        if not frame[target].dtype.is_numeric():
            raise ModelError("regression needs a numeric target")
        y = frame[target].cast(pl.Float64).to_numpy()
        if not np.isfinite(y).all():
            raise ModelError("the target contains infinite or NaN values")
        if len(y) < 20:
            raise ModelError("at least 20 rows with a target are needed")
        folds: Any = KFold(5, shuffle=True, random_state=SEED)
        scoring = {"rmse": "neg_root_mean_squared_error", "mae": "neg_mean_absolute_error",
                   "r2": "r2"}
        primary, higher = "rmse", False
    else:
        y = np.array(frame[target].cast(pl.String).to_list())
        labels, counts = np.unique(y, return_counts=True)
        if not 2 <= len(labels) <= 50:
            raise ModelError("classification needs between 2 and 50 classes")
        if len(y) < 20 or counts.min() < 2:
            raise ModelError("need at least 20 rows and 2 rows in every class")
        folds = StratifiedKFold(min(5, int(counts.min())), shuffle=True, random_state=SEED)
        scoring = {"accuracy": "accuracy", "f1_macro": "f1_macro",
                   "roc_auc": "roc_auc" if len(labels) == 2 else "roc_auc_ovr"}
        primary, higher = "f1_macro", True

    candidates = ALGORITHMS[task] if algorithm == "auto" else (algorithm,)
    leaderboard: list[dict[str, Any]] = []
    for name in candidates:
        model = Pipeline([("prepare", _preprocessor(kinds)), ("model", _estimator(task, name))])
        scores = cross_validate(model, x, y, cv=folds, scoring=scoring, error_score="raise")
        row: dict[str, Any] = {"algorithm": name}
        for metric in scoring:
            values = scores[f"test_{metric}"]
            sign = -1 if metric in ("rmse", "mae") else 1
            row[metric] = clean(float(sign * values.mean()))
            row[f"{metric}_std"] = clean(float(values.std()))
        leaderboard.append(row)
    def primary_score(row: dict[str, Any]) -> float:
        return float(row[primary])

    best = max if higher else min
    chosen = str(best(leaderboard, key=primary_score)["algorithm"])
    model = Pipeline([("prepare", _preprocessor(kinds)), ("model", _estimator(task, chosen))])
    model.fit(x, y)
    report = {
        "primary_metric": primary, "folds": folds.get_n_splits(), "rows": len(x),
        "leaderboard": leaderboard,
        "importance": _importance(model, chosen, x, kinds), "importance_method": "mean |SHAP|",
    }
    return chosen, report, model


def _clustering(frame: pl.DataFrame, kinds: dict[str, str],
                clusters: int | None) -> tuple[str, dict[str, Any], Pipeline]:
    x = _matrix(frame, kinds)
    if len(x) < 10:
        raise ModelError("clustering needs at least 10 rows")
    prepare = _preprocessor(kinds)
    matrix = np.asarray(prepare.fit_transform(x))
    options = [clusters] if clusters else list(range(2, min(9, len(x))))
    trials: list[tuple[float, int, Any]] = []
    for k in options:
        model = KMeans(n_clusters=k, n_init=10, random_state=SEED).fit(matrix)
        if len(set(model.labels_)) < 2:
            continue
        score = silhouette_score(matrix, model.labels_,
                                 sample_size=min(len(x), 5000), random_state=SEED)
        trials.append((float(score), k, model))
    if not trials:
        raise ModelError("the data has no separable groups")
    score, k, model = max(trials, key=lambda item: item[0])
    labels = model.labels_
    centre = matrix.mean(axis=0)
    spread = sum((labels == c).sum() * (model.cluster_centers_[c] - centre) ** 2
                 for c in range(k))
    total = float(np.sum(spread)) or 1.0
    shares = {name: float(np.sum(spread[prepare.output_indices_[f"c{i}"]])) / total
              for i, name in enumerate(kinds)}
    importance = [{"feature": name, "importance": share}
                  for name, share in sorted(shares.items(), key=lambda kv: kv[1], reverse=True)]
    report = {
        "primary_metric": "silhouette", "rows": len(x),
        "leaderboard": [{"algorithm": f"kmeans k={t[1]}", "silhouette": t[0]} for t in trials],
        "clusters": k, "silhouette": score,
        "davies_bouldin": float(davies_bouldin_score(matrix, labels)),
        "sizes": np.bincount(labels, minlength=k).tolist(),
        "importance": importance, "importance_method": "share of between-cluster variance",
    }
    return "kmeans", report, Pipeline([("prepare", prepare), ("model", model)])


def train(frame: pl.DataFrame, task: Task, features: list[str], target: str | None = None,
          algorithm: str = "auto", clusters: int | None = None) -> Trained:
    if not features:
        raise ModelError("choose at least one feature")
    if task != "clustering" and (target is None or target not in frame.columns):
        raise ModelError("choose a target column")
    if target in features:
        raise ModelError("the target cannot also be a feature")
    if algorithm != "auto" and algorithm not in ALGORITHMS[task]:
        raise ModelError(f"unknown algorithm for {task}: {algorithm}")
    total = frame.height
    if total > MAX_ROWS:
        frame = frame.sample(MAX_ROWS, seed=SEED)
    kinds = _kinds(frame, features)
    if task == "clustering":
        chosen, report, model = _clustering(frame, kinds, clusters)
        target = None
    else:
        assert target is not None
        chosen, report, model = _supervised(frame, task, target, kinds, algorithm)
    report["sampled_from"] = total if total > MAX_ROWS else None
    buffer = io.BytesIO()
    joblib.dump({"model": model, "kinds": kinds, "task": task, "target": target}, buffer)
    return Trained(chosen, report, buffer.getvalue())


def predict(artifact: bytes, frame: pl.DataFrame) -> pl.DataFrame:
    """Score a dataset. Only load artifacts written by this application."""
    bundle = joblib.load(io.BytesIO(artifact))
    column = "cluster" if bundle["task"] == "clustering" else "prediction"
    if column in frame.columns:
        raise ModelError(f"the data already has a '{column}' column")
    output = bundle["model"].predict(_matrix(frame, bundle["kinds"]))
    return frame.with_columns(pl.Series(column, output.tolist()))
