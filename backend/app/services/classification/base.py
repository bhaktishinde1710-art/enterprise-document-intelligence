from abc import ABC, abstractmethod
from typing import Dict, Any
from app.services.classification.models import ClassificationResult


class BaseClassifier(ABC):
    """
    Abstract interface for document classifiers.
    Permits swapping TF-IDF baselines with DistilBERT, LayoutLM, or multimodal engines
    without altering service or API business logic.
    """

    @abstractmethod
    def predict(self, text: str, confidence_threshold: float = 0.70) -> ClassificationResult:
        """
        Runs ML inference on document text and returns structured ClassificationResult.
        """
        pass

    @abstractmethod
    def get_model_info(self) -> Dict[str, Any]:
        """
        Returns model metadata including name, version, architecture, and classes.
        """
        pass
