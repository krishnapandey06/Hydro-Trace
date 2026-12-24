"""
Intent-detection evaluation for Hydro-Trace.

Reports precision, recall, F-measure, and van Rijsbergen's E-measure
for each intent, plus macro averages.

E-measure is the complement of F-measure:
    E = 1 - F
Lower E is better. Higher precision, recall, and F are better.
"""

# Gold labels for detect_intent(). Each item is (query, expected intent).
LABELED_QUERIES = [
    ("What is the groundwater extraction of Salem?", "GROUNDWATER_EXTRACTION"),
    ("Show extraction percentage for Pune", "GROUNDWATER_EXTRACTION"),
    ("How much groundwater is extracted in Jaipur?", "GROUNDWATER_EXTRACTION"),
    ("Groundwater extract level of Chennai", "GROUNDWATER_EXTRACTION"),
    ("What is the rainfall in Kerala?", "RAINFALL"),
    ("Show rain data for Rajasthan", "RAINFALL"),
    ("Annual rainfall of Nagpur", "RAINFALL"),
    ("How much rain does Odisha get?", "RAINFALL"),
    ("Groundwater recharge in Punjab", "GROUNDWATER_RECHARGE"),
    ("What is the replenishable recharge of Gujarat?", "GROUNDWATER_RECHARGE"),
    ("Show recharge values for Hyderabad", "GROUNDWATER_RECHARGE"),
    ("Replenishment of groundwater in Bihar", "GROUNDWATER_RECHARGE"),
    ("Which districts are over exploited?", "EXTRACTION_STATUS"),
    ("List over-exploited areas in Tamil Nadu", "EXTRACTION_STATUS"),
    ("Is this block over exploited?", "EXTRACTION_STATUS"),
    ("Show over exploitation status", "EXTRACTION_STATUS"),
    ("What is the groundwater status of Delhi?", "GROUNDWATER_STATUS"),
    ("Show category of Bengaluru", "GROUNDWATER_STATUS"),
    ("Groundwater status for Lucknow", "GROUNDWATER_STATUS"),
    ("What category is Indore in?", "GROUNDWATER_STATUS"),
    ("Hello", "UNKNOWN"),
    ("Tell me about India", "UNKNOWN"),
    ("Who are you?", "UNKNOWN"),
    ("Thanks", "UNKNOWN"),
    # Queries the keyword rules currently miss.
    ("What is the monsoon in Kerala?", "RAINFALL"),
    ("Is Salem critical?", "GROUNDWATER_STATUS"),
    ("Show exploited blocks in Maharashtra", "EXTRACTION_STATUS"),
]


def precision_score(true_positive, false_positive):
    """Precision = TP / (TP + FP)."""
    denominator = true_positive + false_positive
    if denominator == 0:
        return 0.0
    return true_positive / denominator


def recall_score(true_positive, false_negative):
    """Recall = TP / (TP + FN)."""
    denominator = true_positive + false_negative
    if denominator == 0:
        return 0.0
    return true_positive / denominator


def f_measure(precision, recall, beta=1.0):
    """Weighted F-measure. beta=1 is the balanced F1 score."""
    beta_squared = beta ** 2
    denominator = (beta_squared * precision) + recall
    if denominator == 0:
        return 0.0
    return (1 + beta_squared) * precision * recall / denominator


def e_measure(precision, recall, beta=1.0):
    """van Rijsbergen E-measure. E = 1 - F. Lower is better."""
    return 1.0 - f_measure(precision, recall, beta)


def confusion_counts(y_true, y_pred, label):
    true_positive = 0
    false_positive = 0
    false_negative = 0

    for actual, predicted in zip(y_true, y_pred):
        if predicted == label and actual == label:
            true_positive += 1
        elif predicted == label and actual != label:
            false_positive += 1
        elif predicted != label and actual == label:
            false_negative += 1

    return true_positive, false_positive, false_negative


def score_label(y_true, y_pred, label, beta=1.0):
    true_positive, false_positive, false_negative = confusion_counts(
        y_true, y_pred, label
    )
    precision = precision_score(true_positive, false_positive)
    recall = recall_score(true_positive, false_negative)
    f_value = f_measure(precision, recall, beta)
    e_value = e_measure(precision, recall, beta)
    return {
        "label": label,
        "precision": precision,
        "recall": recall,
        "f_measure": f_value,
        "e_measure": e_value,
        "support": sum(1 for actual in y_true if actual == label),
    }


def evaluate(y_true, y_pred, beta=1.0):
    """Per-class scores and macro averages for precision, recall, F, and E."""
    labels = sorted(set(y_true) | set(y_pred))
    per_class = [
        score_label(y_true, y_pred, label, beta)
        for label in labels
    ]

    count = len(per_class) or 1
    macro = {
        "precision": sum(row["precision"] for row in per_class) / count,
        "recall": sum(row["recall"] for row in per_class) / count,
        "f_measure": sum(row["f_measure"] for row in per_class) / count,
        "e_measure": sum(row["e_measure"] for row in per_class) / count,
    }
    correct = sum(actual == predicted for actual, predicted in zip(y_true, y_pred))
    accuracy = correct / len(y_true) if y_true else 0.0
    return per_class, macro, accuracy


def format_report(per_class, macro, accuracy, total):
    lines = [
        "",
        "======= HYDRO-TRACE EVALUATION =======",
        f"Queries : {total}",
        f"Accuracy: {accuracy:.4f}",
        "",
        f"{'Intent':<26} {'Precision':>10} {'Recall':>10} {'F':>10} {'E':>10} {'N':>5}",
        "-" * 75,
    ]
    for row in per_class:
        lines.append(
            f"{row['label']:<26} "
            f"{row['precision']:>10.4f} "
            f"{row['recall']:>10.4f} "
            f"{row['f_measure']:>10.4f} "
            f"{row['e_measure']:>10.4f} "
            f"{row['support']:>5}"
        )
    lines.extend([
        "-" * 75,
        f"{'MACRO AVERAGE':<26} "
        f"{macro['precision']:>10.4f} "
        f"{macro['recall']:>10.4f} "
        f"{macro['f_measure']:>10.4f} "
        f"{macro['e_measure']:>10.4f}",
        "",
        "Precision = TP / (TP + FP)",
        "Recall    = TP / (TP + FN)",
        "F         = 2PR / (P + R)",
        "E         = 1 - F   (lower is better)",
        "",
    ])
    return "\n".join(lines)


def main():
    from intent_entity import detect_intent

    y_true = [label for _, label in LABELED_QUERIES]
    y_pred = [detect_intent(query) for query, _ in LABELED_QUERIES]
    per_class, macro, accuracy = evaluate(y_true, y_pred)
    print(format_report(per_class, macro, accuracy, len(y_true)))

    mismatches = [
        (query, actual, predicted)
        for (query, actual), predicted in zip(LABELED_QUERIES, y_pred)
        if actual != predicted
    ]
    if mismatches:
        print("Mismatches:")
        for query, actual, predicted in mismatches:
            print(f"  [{actual} -> {predicted}] {query}")
    else:
        print("All labeled queries matched.")


if __name__ == "__main__":
    main()
