"""
drift_detector.py
=================
MLOps drift detection utility for Scout AI services.
Compatible with Python 3.10+.
"""

import numpy as np
from scipy.stats import ks_2samp


class DriftDetector:
    """
    Detects data drift using the Kolmogorov-Smirnov two-sample test.

    Usage:
        detector = DriftDetector(threshold=0.05)
        detector.set_reference(reference_data)
        result = detector.check_drift(new_data)
    """

    def __init__(self, threshold: float = 0.05):
        """
        Initialize the drift detector.

        Args:
            threshold: p-value threshold below which drift is considered detected.
        """
        self.threshold = threshold
        self.reference_data: np.ndarray | None = None

    def set_reference(self, data: np.ndarray) -> None:
        """
        Store the reference distribution for future drift comparisons.

        Args:
            data: 1-D numpy array representing the reference distribution.
        """
        self.reference_data = np.asarray(data, dtype=float)

    def check_drift(self, new_data: np.ndarray) -> dict:
        """
        Compare new_data against the reference distribution using KS test.

        Args:
            new_data: 1-D numpy array of new observations.

        Returns:
            dict with keys:
                - drift_detected (bool)
                - score (float): KS statistic
                - p_value (float)
        """
        if self.reference_data is None:
            return {"drift_detected": False, "score": 0.0, "p_value": 1.0}

        new_data = np.asarray(new_data, dtype=float)
        ks_stat, p_value = ks_2samp(self.reference_data, new_data)

        return {
            "drift_detected": bool(p_value < self.threshold),
            "score": float(ks_stat),
            "p_value": float(p_value),
        }

    def check_accuracy_drop(self, current_accuracy: float, baseline: float) -> bool:
        """
        Check whether accuracy has dropped significantly below baseline.

        Args:
            current_accuracy: Current model accuracy (0–1).
            baseline: Baseline accuracy to compare against.

        Returns:
            True if the drop exceeds 0.05.
        """
        return (baseline - current_accuracy) > 0.05

    def check_confidence_drop(self, current_confidence: float, baseline: float) -> bool:
        """
        Check whether prediction confidence has dropped significantly below baseline.

        Args:
            current_confidence: Current average confidence (0–1).
            baseline: Baseline confidence to compare against.

        Returns:
            True if the drop exceeds 0.10.
        """
        return (baseline - current_confidence) > 0.10
