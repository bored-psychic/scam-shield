"""Fixed Lv2c validation baselines. Only train and validation memberships enter models."""
from io import BytesIO
from zipfile import ZipFile

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score, roc_curve

import apk_splits as splits
from shield.apps import features_v2 as recipe


def family_validation(val, scores):
    """Compare each malware family with the same validation-side benign cohort."""
    y = val.label.to_numpy()
    benign = y == 0
    families = val[val.label.eq(1)].groupby("group_id").indices
    positive_indices = np.flatnonzero(~benign)
    for model, score in enumerate(scores):
        fpr, recall, thresholds = roc_curve(y, score, drop_intermediate=False)
        locked = []
        for ceiling in (.01, .05):
            allowed = np.flatnonzero(fpr <= ceiling)
            locked.append(thresholds[allowed[np.argmax(recall[allowed])]])
        profiles = []
        eligible = []
        ranks = np.unique(score, return_inverse=True)[1]
        family_groups = []
        supports = []
        for group, relative in families.items():
            positives = positive_indices[relative]
            indices = np.r_[positives, np.flatnonzero(benign)]
            metrics = [roc_auc_score(y[indices], score[indices]),
                       average_precision_score(y[indices], score[indices]),
                       *(np.mean(score[positives] >= threshold) for threshold in locked)]
            rank, freq = np.unique(ranks[positives], return_counts=True)
            profiles.append((rank, freq, np.cumsum(freq[::-1])[::-1], metrics[2:]))
            family_groups.append(group)
            supports.append(len(positives))
            if len(positives) >= 20:
                eligible.append(metrics)
            if model == 2:
                print("family", group, len(positives), *metrics)
        print("macro", model, len(eligible), *np.mean(eligible, axis=0))
        # Restrict each bootstrap to its contributing units. For a family ranking,
        # evaluate score ties against the shared, resampled benign cohort.
        negative_groups = val.group_id.to_numpy()[benign]
        def intervals(selected):
            unit_ids = np.unique(np.r_[negative_groups, np.asarray(family_groups)[selected]])
            neg_codes = np.searchsorted(unit_ids, negative_groups)
            codes = np.searchsorted(unit_ids, np.asarray(family_groups)[selected])
            rng = np.random.default_rng(splits.SEED)
            draws = []
            for _ in range(2000):
                weights = np.bincount(rng.integers(len(unit_ids), size=len(unit_ids)),
                                      minlength=len(unit_ids))
                negatives = np.bincount(ranks[benign], weights=weights[neg_codes],
                                        minlength=ranks.max() + 1)
                below = negatives.cumsum() - negatives
                total = negatives.sum()
                included = []
                multiplicities = []
                for i, copies in zip(selected, weights[codes]):
                    if copies == 0 or total == 0:
                        continue
                    rank, freq, above, recalls = profiles[i]
                    auc = np.average((below[rank] + negatives[rank] / 2) / total, weights=freq)
                    ap = np.average(copies * above / (copies * above + total - below[rank]),
                                    weights=freq)
                    included.append([auc, ap, *recalls])
                    multiplicities.append(copies)
                if included:
                    draws.append(np.average(included, axis=0, weights=multiplicities))
            return len(draws), np.percentile(draws, [2.5, 97.5], axis=0).tolist()

        print("macro_ci", model, *intervals(np.flatnonzero(np.asarray(supports) >= 20)))
        if model == 2:
            for i, group in enumerate(family_groups):
                print("family_ci", group, *intervals([i]))


def main():
    rows = splits.read_definite()
    keys = ["file", "row_index"]
    common = rows.groupby("Package").label.nunique().loc[lambda counts: counts == 2].index
    for prefix in ("", "time_"):
        train, val = [splits.load_split(prefix + side).merge(
            rows, on=keys, validate="one_to_one") for side in ("train", "validation")]
        vectors = []
        for membership in (train, val):
            parts = []
            for filename, selected in membership.groupby("file"):
                archive = (splits.INPUT / filename.replace(".csv", ".zip")).read_bytes()
                with ZipFile(BytesIO(archive)) as z, z.open(filename) as stream:
                    data = pd.read_csv(stream, usecols=list(recipe.NAMES), dtype=np.uint8)
                part = data.loc[selected.row_index, list(recipe.NAMES)].set_axis(selected.index)
                parts.append(part)
            vectors.append(pd.concat(parts).loc[membership.index].to_numpy())
        x, v = vectors
        y = val.label.to_numpy()
        seen = set(map(bytes, x))
        overlap = np.array([bytes(row) in seen for row in v])
        for label in (0, 1):
            for subset in (False, True):
                mask = (y == label) & (val.Package.isin(common) if subset else True)
                print(prefix, "overlap", label, "repackaged" if subset else "all",
                      int(overlap[mask].sum()), int(mask.sum()))
        scores = [np.full(len(val), train.label.mean())]
        for count_only in (True, False):
            model = LogisticRegression(C=10, solver="liblinear", class_weight="balanced",
                                       random_state=42, max_iter=2000)
            train_x = x.sum(axis=1, keepdims=True) if count_only else x
            val_x = v.sum(axis=1, keepdims=True) if count_only else v
            model.fit(train_x, train.label)
            scores.append(model.predict_proba(val_x)[:, 1])
        if not prefix:
            family_validation(val, scores)
        groups = pd.factorize(val.group_id, sort=True)[0]
        rng = np.random.default_rng(splits.SEED)
        intervals = []
        for _ in range(2000):
            sampled = rng.integers(groups.max() + 1, size=groups.max() + 1)
            weights = np.bincount(sampled, minlength=groups.max() + 1)[groups]
            if len(np.unique(y[weights > 0])) == 2:
                intervals.append([[roc_auc_score(y, s, sample_weight=weights),
                                   average_precision_score(y, s, sample_weight=weights)] for s in scores])
        for i, s in enumerate(scores):
            print(prefix, "baseline", i, "ROC, AP", roc_auc_score(y, s), average_precision_score(y, s),
                  "bounds", np.percentile(np.asarray(intervals)[:, i], [2.5, 97.5], axis=0).tolist(),
                  "valid draws", len(intervals))


if __name__ == "__main__":
    main()
